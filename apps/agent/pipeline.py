"""Pipecat pipeline for a real Twilio call: Deepgram -> OpenAI -> Cartesia."""

from __future__ import annotations

import logging
import os
import time
from datetime import UTC, datetime

from fastapi import WebSocket

from agent.adapters.services import build_cartesia_tts, build_deepgram_stt, build_openai_llm
from agent.greeting import with_disclosure
from agent.hardcoded_tenant import BUSINESS_NAME, GREETING, PERSONA_NAME, records_calls
from agent.latency import summarize
from agent.persistence import save_call
from agent.pricing import CallUsage, estimate_cost
from agent.prompt import system_prompt
from agent.turn_metrics import TurnAccumulator

log = logging.getLogger("agent.pipeline")

_APOLOGY = "Sorry, something went wrong. Please call back."


async def run_pipecat_session(websocket: WebSocket) -> None:
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.frames.frames import TTSSpeakFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import (
        LLMContextAggregatorPair,
        LLMUserAggregatorParams,
    )
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.runner.utils import parse_telephony_websocket
    from pipecat.serializers.twilio import TwilioFrameSerializer
    from pipecat.transports.websocket.fastapi import (
        FastAPIWebsocketParams,
        FastAPIWebsocketTransport,
    )
    from pipecat.workers.runner import WorkerRunner

    started_at = datetime.now(UTC)
    started_mono = time.monotonic()
    accumulator = TurnAccumulator()
    greeting = with_disclosure(GREETING, records_calls=records_calls())
    prompt = system_prompt(business_name=BUSINESS_NAME, persona_name=PERSONA_NAME)
    from_number = "+10000000000"
    messages: object

    class _Probe(FrameProcessor):
        async def process_frame(self, frame: object, direction: object) -> None:
            await super().process_frame(frame, direction)  # type: ignore[arg-type]
            before = len(accumulator.turns)
            accumulator.observe(frame)
            if len(accumulator.turns) > before:
                latest = accumulator.turns[-1]
                log.info(
                    '{"event":"turn_latency","stt_ms":%s,"llm_ttft_ms":%s,"tts_ttfb_ms":%s,"total_ms":%s}',
                    latest.stt_ms,
                    latest.llm_ttft_ms,
                    latest.tts_ttfb_ms,
                    latest.total_ms,
                )
            await self.push_frame(frame, direction)  # type: ignore[arg-type]

    try:
        _transport_type, call_data = await parse_telephony_websocket(websocket)
        body = dict(getattr(call_data, "body", {}) or {})
        from_number = str(
            body.get("from") or getattr(call_data, "from_number", None) or from_number
        )
        account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip() or None
        auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip() or None
        serializer = TwilioFrameSerializer(
            stream_sid=str(call_data["stream_id"]),
            call_sid=str(call_data["call_id"] or ""),
            account_sid=account_sid,
            auth_token=auth_token,
            params=TwilioFrameSerializer.InputParams(auto_hang_up=bool(account_sid and auth_token)),
        )
        transport = FastAPIWebsocketTransport(
            websocket=websocket,
            params=FastAPIWebsocketParams(
                audio_in_enabled=True,
                audio_out_enabled=True,
                add_wav_header=False,
                serializer=serializer,
            ),
        )
        context = LLMContext()
        context.add_message({"role": "system", "content": prompt})
        context.add_message({"role": "assistant", "content": greeting})
        user = LLMContextAggregatorPair(
            context,
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(),
                user_idle_timeout=5.0,
            ),
        )
        pipeline = Pipeline(
            [
                transport.input(),
                build_deepgram_stt(),
                user.user(),
                build_openai_llm(),
                build_cartesia_tts(),
                _Probe(),
                transport.output(),
                user.assistant(),
            ]
        )
        worker = PipelineWorker(
            pipeline,
            params=PipelineParams(
                audio_in_sample_rate=8000,
                audio_out_sample_rate=8000,
                enable_metrics=True,
                enable_usage_metrics=True,
            ),
        )
        runner = WorkerRunner(handle_sigint=False, force_gc=True)
        await runner.add_workers(worker)

        @transport.event_handler("on_client_connected")  # type: ignore[untyped-decorator]
        async def _connected(transport: object, client: object) -> None:
            del transport, client
            await worker.queue_frames([TTSSpeakFrame(greeting)])

        @transport.event_handler("on_client_disconnected")  # type: ignore[untyped-decorator]
        async def _disconnected(transport: object, client: object) -> None:
            del transport, client
            await runner.cancel()

        @user.user().event_handler("on_user_turn_idle")  # type: ignore[untyped-decorator]
        async def _idle(aggregator: object) -> None:
            del aggregator
            still_there = (
                f"Are you still there? This is {PERSONA_NAME}, an AI assistant for {BUSINESS_NAME}."
            )
            await worker.queue_frames([TTSSpeakFrame(still_there)])

        await runner.run()
        messages = context.get_messages()
    except Exception:
        log.exception("pipecat call failed")
        messages = [
            {"role": "assistant", "text": greeting},
            {"role": "assistant", "text": _APOLOGY},
        ]
    ended_at = datetime.now(UTC)
    duration = max(int(time.monotonic() - started_mono), 0)
    transcript = _transcript(messages, greeting)
    heard_caller = any(item["role"] == "user" for item in transcript)
    usage = CallUsage(
        twilio_seconds=float(duration),
        deepgram_seconds=accumulator.usage.deepgram_seconds,
        llm_input_tokens=accumulator.usage.llm_input_tokens,
        llm_cached_input_tokens=accumulator.usage.llm_cached_input_tokens,
        llm_output_tokens=accumulator.usage.llm_output_tokens,
        cartesia_characters=accumulator.usage.cartesia_characters,
    )
    try:
        await save_call(
            from_number=from_number,
            started_at=started_at,
            ended_at=ended_at,
            duration_sec=duration,
            outcome="completed" if heard_caller else "abandoned",
            transcript=transcript,
            latency_stats=summarize(accumulator.turns),
            cost_breakdown=estimate_cost(usage),
        )
    except Exception:
        log.exception("failed to save call")


def _transcript(messages: object, greeting: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if isinstance(messages, list):
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", ""))
            content = message.get("content", "")
            if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
                rows.append({"role": role, "text": content})
    if not any(row["text"] == greeting for row in rows):
        rows.insert(0, {"role": "assistant", "text": greeting})
    return rows
