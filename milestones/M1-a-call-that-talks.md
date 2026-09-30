# M1: A call that talks

Status: NOT STARTED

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

- [ ] All M0 checks still pass.
- [ ] Unit tests for latency calc, cost calc, audio conversion, signature validation pass.
- [ ] `simulate_call.py` against a locally running agent with **stub** providers completes a round trip: greeting audio received, a caller WAV is sent, response audio received, a `calls` row is written with `latency_stats` and `cost_breakdown` populated.
- [ ] `simulate_call.py` with **real** providers (agent runs this once locally with the human's keys) produces a coherent text transcript in the `calls` row; paste the transcript into the handoff report.
- [ ] Log output contains one structured latency record per turn with all four sub-latencies present.
- [ ] Webhook rejects requests with an invalid Twilio signature (test).
- [ ] Lint, typecheck, CI green.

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

- Completed on:
- What works:
- What is untested or partially tested:
- Measured p50 / p95 latency on the manual test call:
- Measured cost per minute on the manual test call:
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
