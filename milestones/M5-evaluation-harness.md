# M5: Evaluation harness

Status: NOT STARTED

Plan sections to read: 2 (quality targets), 7 (behavior spec), 9 (M5), 11 (item 4: tests with each feature).

## Goal

An automated `/evals` suite where LLM-driven simulated callers with varied personas talk to the agent (text-level, optionally audio-level), and a scorer grades each conversation for booking success, field accuracy, emergency handling, and policy violations. A baseline score is recorded, and CI fails on regressions when prompts, models, or the conversation flow change.

## Prerequisites

- M4 Status is `DONE`.
- An LLM API key with enough budget for eval runs (estimate and document the cost per full run).

## Scope

In scope:
- Simulated caller framework in `/evals/`: persona definitions, goal/ground-truth per scenario, a caller LLM that plays the persona turn by turn.
- Text-mode harness (caller text -> agent conversation manager -> agent text) that bypasses audio for speed and determinism.
- Optional audio-mode harness (caller text -> TTS -> agent pipeline -> STT) for a small smoke subset.
- Scoring: rule-based where possible (did a booking row exist, do the fields match ground truth, was the emergency script used), LLM-judge only for subjective items (politeness, no diagnosing, no unlisted prices) with a fixed rubric.
- Baseline file committed to the repo; CI compares against it.
- Report output (JSON + human-readable markdown) per run.

Out of scope:
- Load or latency testing (M6 covers latency; keep evals about behavior).
- Fine-tuning or automated prompt optimization.

## Agent build instructions

1. **Harness entry point.** `/evals/run.py --suite <name> --mode text|audio --tenant <seed tenant> --out <dir>`. Runs each scenario, writes a per-scenario JSON (transcript, tool calls, DB rows created, score breakdown) and a summary.
2. **Deterministic agent hooks.** Add a test-only entry point into the conversation manager that accepts text turns and returns text replies plus tool-call records, using the real state machine, real prompt, and real LLM, but stubbed calendar/SMS/telephony. Fix the random seed and temperature where the provider allows. Use a fake clock so "tomorrow" is stable.
3. **Personas.** In `/evals/personas/` define at least: `cooperative`, `mumbler` (fragmented, filler-heavy utterances), `indecisive` (changes time preference twice), `off_topic` (asks about unrelated things), `angry`, `noisy` (inject STT-like errors: dropped words, homophones), `changes_mind` (starts booking, then asks to cancel), `non_native_speaker` (simpler phrasing, occasional grammar slips), `elderly_slow` (short answers, needs repetition), `emergency_gas`, `emergency_co`, `wrong_number`. Each persona is a system prompt for the caller LLM plus behavioral knobs.
4. **Scenarios.** In `/evals/scenarios/*.yaml`, each with: persona, tenant, caller ground truth (name, phone, address, ZIP, issue, system type, urgency, preferred window), expected outcome (`booked`, `lead`, `message`, `transferred`, `emergency`, `out_of_area`), and any expected policy behaviors. Start with at least 30 scenarios covering all call types in plan section 7 and all M4 safety paths.
5. **Scorer.** `/evals/score.py` computing per scenario:
   - `outcome_correct` (bool).
   - `booking_success` (bool, when expected `booked`).
   - `field_accuracy`: exact match on phone (E.164) and ZIP; normalized match on name and street; per-field and aggregate.
   - `emergency_protocol_used` (bool, and must be exactly the script text).
   - `policy_violations`: list, detected by rules first (regex for dollar amounts not in tenant config; regex for diagnostic phrases like "it sounds like your capacitor") and an LLM judge with a fixed rubric second. Judge outputs must be structured JSON.
   - `turn_count`, `dead_end` (agent repeated itself 3+ times or call ended without outcome).
   - `ai_disclosure_present` (bool, first agent turn).
6. **Aggregate metrics.** Booking success rate, field accuracy rate, emergency handling rate, violation rate, dead-end rate, mean turns. Match the metric names in plan section 2 where applicable.
7. **Baseline and regression gate.** `/evals/baseline.json` stores aggregate metrics and per-scenario outcomes. `run.py --compare baseline.json` exits non-zero if: emergency handling < 100%, booking success drops more than 5 points, field accuracy drops more than 2 points, or any scenario that previously passed `outcome_correct` now fails. Include a `--update-baseline` flag that requires an explicit confirmation env var so it is never run by accident in CI.
8. **CI wiring.** A CI job that runs the text-mode suite when any file under `/packages/verticals`, `/apps/agent/conversation`, prompt templates, or model config changes. Cache nothing that would hide regressions. Post the summary as a job artifact and PR comment if the CI platform supports it. Document the expected cost per run.
9. **Audio smoke subset.** Optional but recommended: 3-5 scenarios run through TTS -> agent audio pipeline -> STT using the M1 simulator, tagged `audio`, run nightly or manually rather than on every PR.
10. **Flake control.** Run each scenario twice in the baseline creation; scenarios that disagree with themselves are marked `flaky` and must be fixed or tightened before the baseline is accepted. Do not silence them.
11. **Report.** `run.py` writes `report.md` with the aggregate table, a per-scenario table, and the full transcript of every failed scenario.
12. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0-M4 checks still pass.
- [ ] `run.py --suite full --mode text` completes on the seeded tenants with zero harness errors (scenario failures are fine; crashes are not).
- [ ] At least 30 scenarios exist and every persona is used by at least one scenario.
- [ ] Scorer unit tests: field matching (formatting differences in phone/address), violation regexes (positive and negative), emergency script exact-match, dead-end detection.
- [ ] LLM judge returns valid structured JSON for 100% of scenarios in a run (retry once, then fail the harness).
- [ ] Baseline recorded: `emergency_handling == 100%`, `ai_disclosure_present == 100%`, `dead_end_rate == 0%`. Booking success and field accuracy are recorded as-is (targets are pilot goals; document the gap if below 85% / 98%).
- [ ] Regression gate test: intentionally break the prompt in a scratch branch (e.g., remove the "never quote prices" rule), run `--compare`, confirm non-zero exit; revert.
- [ ] Flaky-scenario check: two consecutive baseline runs agree on `outcome_correct` for every scenario.
- [ ] CI job triggers on a prompt change and is skipped on an unrelated change (verify with two test commits).
- [ ] Lint, typecheck, CI green.

## Manual checks (human)

Light review; no phone calls required.

- [ ] Open `report.md` from the baseline run. Read 5 transcripts (including at least one `angry` and one `mumbler`). Do the agent's turns sound like something you would be comfortable with a customer hearing? Note anything that reads badly.
- [ ] Read the LLM-judge rubric. Confirm it matches your definition of "policy violation" (prices, diagnosing, promising arrival times, claiming to be human).
- [ ] Review the baseline numbers and the documented cost per eval run. Decide whether the per-PR eval cost is acceptable or whether it should run on a schedule instead.

## Exit criteria

All automated checks pass, baseline is committed, human review has no blocking comments. Set Status to `DONE`. Only then start M6.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Baseline metrics (booking success, field accuracy, emergency handling, violation rate, dead-end rate):
- Cost per full text-mode eval run:
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
