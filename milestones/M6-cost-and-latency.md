# M6: Cost and latency optimization

Status: NOT STARTED

Plan sections to read: 2 (quality targets table), 3 (Tech stack notes on caching), 9 (M6).

## Goal

Hit, or document the gap to, the section 2 targets: p50 turn latency < 800 ms, p95 < 1500 ms, and all-in cost per minute in the $0.05-0.10 range. Achieve it with pre-rendered TTS for fixed phrases, prompt caching and trimming, a small default model with escalation, and a cost report script. Quality (M5 eval scores) must not regress.

## Prerequisites

- M5 Status is `DONE` and a baseline is committed. The eval suite is the guardrail for every optimization here.
- At least 10 real or simulated calls with M1-style latency and cost logs to serve as the "before" measurement.

## Scope

In scope:
- TTS phrase cache: pre-render greeting (per tenant), confirmations, fillers ("one moment", "got it"), emergency script, and common read-back frames; store as audio files keyed by (voice_id, text hash).
- Prompt caching (provider-side) and prompt trimming (shorter system prompt, sliding-window or summarized history).
- Model tiering: small model by default, escalation to a larger model only on defined triggers (repeated misunderstanding, complex FAQ question, judge flags).
- Filler/acknowledgement audio played while the LLM is thinking, if it improves perceived latency without sounding fake.
- Tuning of VAD/endpointing parameters for faster turn detection without cutting callers off.
- `/scripts/cost_report.py`: cost per call and per minute, per tenant, broken down by telephony/STT/LLM/TTS, over a date range.
- Latency dashboard-ready stats (per-turn sub-latencies aggregated per call and per day).

Out of scope:
- Changing providers wholesale (a provider swap is fine to evaluate, but only ship it if evals hold and the human agrees).
- Dashboard UI (M7). The cost report is CLI/markdown/CSV here.

## Agent build instructions

1. **Measure first.** Write `/scripts/latency_report.py` that reads `calls.latency_stats` and per-turn logs and prints p50/p95 of total turn latency and of each sub-latency (STT final, LLM TTFT, TTS TTFB, network/pipeline overhead) across a date range. Run it on the existing calls and paste the "before" numbers into the handoff report. Do the same with `cost_report.py` (step 7) before optimizing.
2. **TTS phrase cache.** Implement `CachedTTS` wrapping the `TTS` interface: on `speak(text, voice_id)`, if a cached file exists for `(voice_id, normalized_text)`, stream it; otherwise call the underlying provider and store the result. Add `/scripts/prerender_phrases.py` that renders the fixed-phrase list for every tenant's voice (greeting, disclosure, confirmations, fillers, emergency script, message-taking prompts). Store in a local directory or object storage path from env; make the path configurable. Add cache-hit metrics to the per-call cost breakdown (cached characters cost $0).
3. **Templated read-backs.** Where possible, make read-back and confirmation phrasing deterministic templates (from the state machine, not the LLM) so they can be cached and so the LLM has fewer turns to generate.
4. **Prompt trimming.** Reduce the system prompt: move rarely needed FAQs behind a `lookup_faq(question)` tool instead of inlining all of them, compress policy text, and remove redundancy. Keep history as a sliding window of the last N turns plus a running structured summary of captured fields (the state machine already holds them). Measure tokens per turn before/after.
5. **Prompt caching.** Order the prompt so the static portion (persona rules, never-do list, tool schemas) comes first and is byte-stable across turns and calls for a tenant, so provider prompt caching hits. Verify cache hits via provider usage metadata and log them.
6. **Model tiering.** Default to the small model. Define escalation triggers in code (not the LLM): two consecutive `submit_field` validation failures, a FAQ question the small model answered with "I don't know" that `lookup_faq` did find, or a caller explicitly confused. On escalation, switch the model for the rest of the call and log it. Make the models configurable per tenant (`llm_model`, `llm_model_escalated`).
7. **Cost report.** `/scripts/cost_report.py --tenant <id|all> --from <date> --to <date> --format md|csv|json`. Output: total minutes, total cost, cost per minute, breakdown by layer, cached-TTS savings, model-tier distribution, top 5 most expensive calls with links to their call IDs. Reads unit prices from the M1 `pricing.py` config; add a test that fails if any provider used in a call has no price entry.
8. **Endpointing and VAD tuning.** Experiment with Deepgram endpointing / utterance-end settings and Pipecat VAD parameters. Measure with the audio-mode eval subset and real calls. Ship the setting that lowers p50 without increasing the "agent cut me off" rate (add a scenario to the audio smoke suite where the caller pauses mid-sentence and check the agent does not respond prematurely).
9. **Filler audio (optional).** If LLM TTFT is the dominant latency and > ~600 ms, play a short cached acknowledgement ("Sure." / "Okay, let me check.") while generating. Only use it for turns where a tool call or slot lookup is happening; do not use it on every turn. Evaluate with the human (manual check) since this is a taste call.
10. **Guardrail.** After every optimization step, run the M5 eval suite with `--compare baseline.json`. If it regresses, revert or fix before continuing. Record eval results per optimization in `docs/optimization-log.md`.
11. **Re-measure.** Run `latency_report.py` and `cost_report.py` on at least 10 new calls (simulator audio mode plus real calls). Paste "after" numbers in the handoff report next to the "before" numbers.
12. **Tests.** Unit: cache key normalization (whitespace, punctuation, case), cache hit/miss path, escalation trigger logic, cost report math against synthetic call rows, pricing coverage test. Integration: a scripted call through `CachedTTS` logs cache hits for the greeting and confirmations.
13. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0-M5 checks still pass.
- [ ] M5 eval suite passes `--compare baseline.json` after all optimizations (no regression beyond thresholds; emergency handling still 100%).
- [ ] `prerender_phrases.py` runs for both seeded tenants and produces files; a second run is a no-op (idempotent).
- [ ] Scripted call: greeting, at least one confirmation, and the emergency script are served from cache (assert cache-hit log lines and `cost_breakdown.tts_cached_chars > 0`).
- [ ] Average prompt tokens per turn reduced versus the M5 baseline (record before/after numbers; require at least a 25% reduction or a written explanation of why not).
- [ ] Provider prompt-cache hit rate is logged and > 0 on multi-turn calls (if the provider supports it; otherwise document).
- [ ] Escalation trigger unit tests pass; a scripted "confused caller" scenario shows exactly one model switch in the logs.
- [ ] `cost_report.py` output on synthetic data matches hand-computed expected values (test).
- [ ] Pricing coverage test passes: every provider/model referenced in code has a unit price.
- [ ] Audio smoke suite: "pause mid-sentence" scenario passes (agent waits).
- [ ] `latency_report.py` "after" run on at least 10 calls: p50 and p95 recorded. If p50 >= 800 ms or p95 >= 1500 ms, a gap analysis exists in `docs/optimization-log.md` naming the dominant sub-latency and options.
- [ ] `cost_report.py` "after" run: cost per minute recorded. If above $0.10, a gap analysis exists.
- [ ] Lint, typecheck, CI green.

## Manual checks (human)

- [ ] **Make 3 real calls** (one booking, one FAQ-only, one emergency). Does the conversation feel faster than in M3/M4? Are there any awkward gaps?
- [ ] Listen for the cached phrases (greeting, confirmations). They must sound identical in voice and volume to the live-generated speech; no audible seams or level jumps.
- [ ] If filler audio was enabled: does "Sure, let me check" feel natural, or does it feel canned? Decide keep/remove.
- [ ] Interrupt the agent during a cached phrase (e.g., during the greeting). Barge-in must still work.
- [ ] Speak with a natural mid-sentence pause ("my address is... 1420 West Elm"). The agent should not jump in during the pause.
- [ ] Read the before/after latency and cost tables in the handoff report and the gap analysis, if any. Decide whether the remaining gap is acceptable for the pilot or needs another pass before M7.

## Exit criteria

All automated checks pass and the human confirms all manual checks (including the go/no-go on any remaining gap). Set Status to `DONE`. Only then start M7.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Before -> after p50 / p95 latency:
- Before -> after cost per minute:
- Before -> after prompt tokens per turn:
- Eval suite result versus baseline:
- Gap analysis (if targets not met):
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
