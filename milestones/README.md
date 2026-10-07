# Milestones

This folder breaks `../hvac-ai-receptionist-build-plan.md` into one file per milestone. The build plan remains the source of truth for product and architecture decisions; these files are the execution checklist.

## Rules for the agent

1. Read `../hvac-ai-receptionist-build-plan.md` in full before starting any milestone.
2. Work on **exactly one milestone at a time**, in order: M0 -> M1 -> ... -> M8.
3. Do not start a milestone until the previous milestone's **Status** is `DONE`. If it is `BLOCKED` or `IN PROGRESS`, finish or resolve it first.
4. Within a milestone, follow the **Agent build instructions** in order. Keep commits small and reviewable.
5. Run every check under **Automated checks (agent must pass)**. All of them must pass before the milestone can be handed off. Do not skip, mark as flaky, or disable a test to get green.
6. Some milestones have **Manual checks (human)**. The agent cannot mark these as passed. When the automated checks are green, the agent writes the handoff report, sets Status to `AWAITING HUMAN CHECK`, and stops. The human runs the manual checks and sets Status to `DONE` (or reports failures, and the agent returns to fixing).
7. If a milestone has no manual checks, the agent may set Status to `DONE` once automated checks pass and the handoff report is written.
8. Before using any third-party SDK (Pipecat, Twilio, Deepgram, Cartesia, Google Calendar), check the current official documentation. Do not rely on memory.
9. Never commit secrets. Every credential lives in environment variables and is documented in `.env.example`. The agent edits `.env.example` only. The owner copies new or changed variables into `.env`.
10. If something in a milestone is ambiguous or requires a product decision, record it under **Decisions needed** in the handoff report and choose the simplest reasonable default so work can continue. Do not silently widen or narrow scope.

## Status values

Each milestone file has a `Status:` line near the top. Allowed values:

| Value | Meaning |
|---|---|
| `NOT STARTED` | Prerequisites may not be met; no work done |
| `IN PROGRESS` | Agent is actively working |
| `AWAITING HUMAN CHECK` | Automated checks pass; manual checks pending |
| `BLOCKED` | Cannot proceed; reason recorded in the handoff report |
| `DONE` | All automated and manual checks pass; next milestone may start |

## Milestone index

| # | File | Title | Human check needed? |
|---|---|---|---|
| M0 | [M0-foundation.md](M0-foundation.md) | Foundation | Light (review only) |
| M1 | [M1-a-call-that-talks.md](M1-a-call-that-talks.md) | A call that talks | Yes (real phone call) |
| M2 | [M2-multi-tenant-config.md](M2-multi-tenant-config.md) | Multi-tenant config | Yes (call two numbers) |
| M3 | [M3-intake-and-booking.md](M3-intake-and-booking.md) | Intake and booking flow | Yes (end-to-end booking) |
| M4 | [M4-safety-fallbacks-handoff.md](M4-safety-fallbacks-handoff.md) | Safety, fallbacks, human handoff | Yes (emergency and transfer calls) |
| M5 | [M5-evaluation-harness.md](M5-evaluation-harness.md) | Evaluation harness | Light (review baseline) |
| M6 | [M6-cost-and-latency.md](M6-cost-and-latency.md) | Cost and latency optimization | Yes (listen for audio quality) |
| M7 | [M7-dashboard-and-onboarding.md](M7-dashboard-and-onboarding.md) | Dashboard and onboarding | Yes (onboard a tenant) |
| M8 | [M8-pilot-hardening.md](M8-pilot-hardening.md) | Pilot hardening | Yes (pilot go/no-go) |

## Handoff report format

Every milestone ends with the agent filling in the **Handoff report** section of that milestone file:

```
### Handoff report
- Completed on: <date>
- What works: ...
- What is untested or partially tested: ...
- Known issues: ...
- Decisions needed from the owner: ...
- Commands to reproduce the automated checks: ...
```
