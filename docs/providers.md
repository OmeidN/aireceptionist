# Provider versions (pinned 2026-10-03)

Checked against current docs and the installed packages before writing the M1 call path.

| Piece | Version | Notes |
|---|---|---|
| Pipecat | `pipecat-ai` 1.12.0 | Pipeline is `Pipeline` + `PipelineWorker` + `WorkerRunner`. Twilio uses `FastAPIWebsocketTransport` and `TwilioFrameSerializer`. Docs: https://docs.pipecat.ai/pipecat/telephony/twilio-websockets |
| Deepgram | `deepgram-sdk` 7.12.0, via Pipecat `DeepgramSTTService` | Model `nova-3`, interim results, smart format. Keyword boosting is the `keyterm` setting (not the older `keywords` list). |
| OpenAI | `openai` 3.24.0, via Pipecat `OpenAILLMService` | Default model `gpt-4.1-mini` (`LLM_MODEL`). The system prompt is the first context message so automatic prompt caching can apply once the prompt exceeds the provider's minimum (about 1024 tokens). M1's prompt is shorter than that, so cache hits are not expected yet. |
| Cartesia | via Pipecat `CartesiaTTSService` | Voice from `CARTESIA_DEFAULT_VOICE_ID`, otherwise Pipecat's sample voice `71a7ad14-091c-4e8e-a314-022ece01c121`. |
| Twilio | `twilio` 9.11.2 | Inbound webhook returns TwiML `<Connect><Stream>`. Media is 8 kHz mu-law. Signature check uses `RequestValidator`. `PUBLIC_BASE_URL` must be the URL Twilio calls. |
| Silero VAD | Pipecat extra `silero` | Used for endpointing and barge-in on the real (non-stub) path. |

Unit prices used for cost estimates live in `apps/agent/pricing.json` (list prices as of this date, not an invoice).
