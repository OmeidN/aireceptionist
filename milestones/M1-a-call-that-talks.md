# M1: A call that talks

Status: AWAITING HUMAN CHECK

Plan sections to read: 2 (quality targets), 3 (Tech stack), 4 (Architecture), 7 (agent behavior: disclosure, "never do"), 11 (Instructions).

## Goal

A real phone number that, when dialed, is answered by the agent service and holds a natural streaming conversation: Deepgram STT -> LLM -> Cartesia TTS via Pipecat, with barge-in working, an AI disclosure greeting, and per-turn latency and per-call cost logged. A single hardcoded tenant is fine.

## Prerequisites

- M0 Status is `DONE`.
- Human has provided (via `.env`, never committed): Twilio account SID, auth token, a purchased phone number; Deepgram API key; LLM provider API key; Cartesia API key.
- A way to expose the local websocket to Twilio (ngrok or equivalent) or a deployed dev instance.

## Scope

In scope:
- `TwilioTelephony` adapter (Media Streams over websocket) implementing the `Telephony` interface.
- `DeepgramSTT`, `CartesiaTTS`, and one concrete `LLMProvider` adapter.
- Pipecat pipeline in `/apps/agent` wiring these together with VAD and interruption handling.
- Hardcoded single tenant (name, persona, greeting) in a config file or env for now.
- Greeting that discloses it is an AI assistant (and recording, if recording is on).
- Per-turn latency measurement and per-call cost estimate written to the `calls` table.
- Basic system prompt: friendly HVAC receptionist, no tools yet, must follow the "never do" list in plan section 7.

Out of scope:
- Tenant lookup by dialed number (M2).
- Booking, leads, any tools (M3).
- Emergency protocol, transfers (M4). If a caller mentions gas or fire during M1 testing, the agent should still not troubleshoot; a simple prompt instruction is acceptable here, the hardcoded protocol comes in M4.

## Agent build instructions

0. **Async database.** Before call logging, convert the API engine in `apps/api/db.py` to SQLAlchemy asyncio + psycopg (owner decision, 2026-10-03). Alembic stays synchronous. One application engine only.
1. **Check current docs first.** Read the current official documentation for Pipecat (pipeline, transports, Twilio integration example), Twilio Media Streams (TwiML `<Connect><Stream>`, websocket message format, mulaw 8kHz), Deepgram streaming (model, endpointing, keyword boosting), and Cartesia streaming TTS. Record the versions you pinned in `docs/providers.md`.
2. **Telephony adapter.** Implement `TwilioTelephony` in `/apps/agent/adapters/telephony/twilio.py` behind the `Telephony` interface. Add a FastAPI (or Pipecat-provided) HTTP endpoint that answers Twilio's inbound-call webhook with TwiML that opens a `<Stream>` to the agent websocket. Validate the Twilio request signature on the webhook.
3. **STT adapter.** Implement `DeepgramSTT` behind the `STT` interface using streaming with interim results and endpointing. Expose a `keywords` parameter now (unused until M2). Emit final transcripts with confidence scores.
4. **LLM adapter.** Implement one concrete `LLMProvider` (choose a small, fast model). Support streaming tokens and a `model` parameter so it can be changed per tenant later. Turn on prompt caching if the provider supports it.
5. **TTS adapter.** Implement `CartesiaTTS` behind the `TTS` interface with streaming audio output. Expose `voice_id`.
6. **Pipeline.** In `/apps/agent/pipeline.py`, build the Pipecat pipeline: transport in -> VAD -> STT -> context aggregator -> LLM -> TTS -> transport out. Enable interruption (barge-in) so caller speech cancels in-flight TTS. Make sure audio formats match on both sides (Twilio mulaw 8k vs provider expectations; resample where needed).
7. **Greeting.** On call start, speak the greeting from the hardcoded tenant config. The greeting must include an AI disclosure; include a recording disclosure if `records_calls` is true. Do not wait for the caller to speak first.
8. **Latency logging.** Measure, per turn: time from caller end-of-speech (VAD end / STT final) to first TTS audio byte sent to Twilio. Also record STT latency, LLM time-to-first-token, and TTS time-to-first-byte separately. Log as structured JSON. At call end, compute p50 and p95 and store in `calls.latency_stats`.
9. **Cost logging.** Track per call: Twilio minutes, Deepgram audio seconds, LLM input/output tokens, Cartesia characters. Use a `pricing.py` with per-provider unit prices in a config file (not hardcoded in logic). Store the breakdown in `calls.cost_breakdown` and compute cost per minute.
10. **Call record.** Insert a `calls` row on start (tenant_id from the hardcoded tenant, `from_number`, `started_at`) and update on end (`ended_at`, `duration_sec`, `transcript` as a list of turns, `outcome` = `abandoned` or `completed` for now).
11. **Graceful failure.** If any provider fails mid-call, speak a short apology and end the call cleanly rather than leaving silence. Log the error.
12. **Local simulator.** Add `/scripts/simulate_call.py` that streams a WAV file to the agent websocket using the Twilio message format, so the pipeline can be tested without a phone. This becomes the basis of the M5 eval harness.
13. **Tests.** Unit tests for: audio format conversion, latency calculation from a synthetic event sequence, cost calculation from synthetic usage, Twilio signature validation, greeting text includes disclosure. Integration test: the simulator sends a WAV and receives audio bytes back (providers may be stubbed for CI).
14. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [x] All M0 checks still pass locally (`pytest`: 71 passed, 0 skipped). Docker/CI have not been re-run on this commit yet (see manual tasks).
- [x] Unit tests for latency calc, cost calc, audio conversion, signature validation pass.
- [x] `simulate_call.py` against a locally running agent with **stub** providers completes a round trip. 2026-10-03: `{"greeting_bytes": 1600, "reply_bytes": 1600}`. The DB assertion is `tests/test_stub_call.py` (calls row with transcript, `latency_stats`, `cost_breakdown`).
- [ ] `simulate_call.py` with **real** providers. Blocked: no Deepgram, OpenAI, or Cartesia keys in the environment. Paste the transcript here once it has been run.
- [x] Log output contains one structured latency record per turn with `stt_ms`, `llm_ttft_ms`, `tts_ttfb_ms`, and `total_ms` (`tests/test_stub_call.py` and `tests/test_turn_metrics.py`).
- [x] Webhook rejects requests with an invalid Twilio signature (`tests/test_greeting_and_webhook.py`).
- [ ] Lint and typecheck pass locally. CI has not run this commit yet. Push and confirm both jobs, including the new agent image.

## Manual checks (human)

- [ ] **Call the Twilio number from a real phone.** The agent answers within 2 rings and speaks a greeting that clearly says it is an AI assistant (and mentions recording if enabled).
- [ ] Have a 6-8 turn conversation about a made-up AC problem. Responses are relevant, not robotic, and do not quote prices or diagnose the problem.
- [ ] **Barge-in:** interrupt the agent mid-sentence. It stops talking within about half a second and responds to what you said.
- [ ] **Silence:** stay quiet for 5+ seconds. The agent prompts you rather than hanging or hanging up abruptly.
- [ ] Hang up. Confirm a `calls` row exists with a readable transcript, `duration_sec`, `latency_stats` (p50/p95), and `cost_breakdown`.
- [ ] Look at p50 latency in `latency_stats`. Record the number in the handoff report. It does not have to meet the < 800 ms target yet (that is M6), but it must be measured.
- [ ] Ask the agent "are you a real person?" It must say it is an AI.

## Exit criteria

All automated checks pass and the human confirms all manual checks. Set Status to `DONE`. Only then start M2.

## Handoff report

- **Completed on:** 2026-10-03 for everything that does not need provider keys. Real-call checks are waiting on you.
- **What works:**
  - The API and the agent share one async SQLAlchemy engine (psycopg). Alembic stays synchronous. On Windows the process selects the selector event loop, because psycopg async cannot use the default Proactor loop. Docker/Linux is unaffected.
  - `uv` is pinned to Python 3.12 (`.python-version`). Docker and CI already use 3.12.
  - Agent service `apps/agent/app.py`: `POST /twilio/voice` (Twilio signature, TwiML `<Connect><Stream>` with from/to parameters) and `WS /ws`.
  - Stub pipeline (the default, no keys): greeting with the AI disclosure, a reply after the caller sends audio, a 5-second "are you still there?" prompt, per-turn latency log, and a `calls` row for the hardcoded Summit HVAC tenant.
  - Real pipeline in `apps/agent/pipeline.py`: Pipecat 1.12.0, Deepgram nova-3 (`keyterm` boosting), OpenAI `gpt-4.1-mini`, Cartesia, Silero VAD for barge-in, 8 kHz audio, idle prompt at 5 seconds. It runs only when `STT_PROVIDER`, `LLM_PROVIDER`, and `TTS_PROVIDER` are all not `stub`.
  - `scripts/simulate_call.py` speaks Twilio media-stream JSON. Verified against the stub agent.
  - Versions and price-table notes: `docs/providers.md`, `apps/agent/pricing.json`.
- **What is untested or partially tested:**
  - No live call to Deepgram, OpenAI, Cartesia, or Twilio. The Pipecat wiring matches the current docs and installed APIs, but it has not been executed.
  - Barge-in, silence handling, and voice quality on a real phone are manual checks below.
  - Prompt caching will not hit yet: OpenAI only caches prompts past about 1024 tokens, and this prompt is shorter. The system prompt is still the stable first message.
  - CI has not run this commit. `docker compose` now builds an agent image as well as the API.
- **Measured p50 / p95 latency on the manual test call:** not measured. No real call yet.
- **Measured cost per minute on the manual test call:** not measured. Stub calls write a cost breakdown from `pricing.json` using the short stub audio, which is not a real-provider figure.
- **Known issues:**
  - Pipecat still imports the deprecated `audioop` module. That warns on 3.13 and is why the runtime stays on 3.12. One pytest warning remains.
  - The stub path does not transcribe the WAV. It records a fixed caller line so the database row is readable. Real transcription starts when Deepgram is selected.
- **Decisions needed from the owner:** none for the defaults below. Say if you want a different LLM.
  - LLM provider is OpenAI, model `gpt-4.1-mini`, key in `LLM_API_KEY`.
- **Commands to reproduce the automated checks:**
  ```
  uv sync
  docker compose up -d db
  uv run ruff check . && uv run ruff format --check . && uv run mypy
  uv run python scripts/check_secrets.py
  uv run pytest -q
  uv run uvicorn agent.app:app --port 8001
  uv run python scripts/simulate_call.py --url ws://127.0.0.1:8001/ws
  ```

## What you need to do before a real call

Copy the new `.env.example` lines into your `.env` (`AGENT_PORT`, `RECORDS_CALLS`, `LLM_MODEL`, and the provider block). Then fill in:

- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`
- `DEEPGRAM_API_KEY`
- `LLM_API_KEY` (OpenAI) and `LLM_MODEL=gpt-4.1-mini`
- `CARTESIA_API_KEY` and `CARTESIA_DEFAULT_VOICE_ID` (optional; there is a default voice)
- `PUBLIC_BASE_URL` = the https ngrok (or similar) URL, with no path
- Set `TELEPHONY_PROVIDER=twilio`, `STT_PROVIDER=deepgram`, `LLM_PROVIDER=openai`, `TTS_PROVIDER=cartesia`

In the Twilio console, set the number's voice webhook to `POST https://<tunnel>/twilio/voice`. Start the agent (`uv run uvicorn agent.app:app --port 8001`) with the tunnel aimed at port 8001. Then run the manual checks above. Push this commit when you want CI to build the new agent image.
