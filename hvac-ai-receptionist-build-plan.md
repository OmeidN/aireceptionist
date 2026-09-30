# HVAC AI Receptionist: Build Plan

> This file is the source of truth for the project. Read it fully before writing code. Work one milestone at a time, keep changes small and reviewable, and stop at the end of each milestone to report what was done and what is unverified.

## 1. Product summary

A multi-tenant AI phone receptionist for HVAC companies. It answers inbound calls, answers common questions, gathers customer and job details, handles emergencies safely, and books appointments. One core codebase serves many businesses; each business is customized through configuration (data), not code forks.

- **First vertical:** HVAC (residential service and maintenance). Other verticals come later, so keep vertical-specific logic isolated.
- **Business model:** Sold to many small HVAC businesses on a monthly plan with included minutes.
- **Top priorities:** (1) high call quality, (2) low cost per minute. Build from scratch on open-source components; avoid paid orchestration platforms (Vapi, Retell, etc.).

## 2. Goals, non-goals, and quality targets

### Goals
- Answer every inbound call, 24/7, with a natural, fast conversation.
- Capture a complete, validated lead (name, callback number, service address, issue, urgency).
- Book real appointments on the tenant's calendar without double-booking.
- Escalate to a human or take a message whenever it cannot safely handle the call.
- Give the business a dashboard of calls, leads, bookings, transcripts, and summaries.

### Non-goals (for now)
- Outbound calling or marketing texts (avoids TCPA exposure).
- Kubernetes or multi-region deployment (design so it can come later).
- Model fine-tuning. Customize with prompts, config, and retrieval only.
- Other verticals, payments, invoicing, or dispatch/routing of technicians.

### Starting quality targets (adjust after the first pilot)
| Metric | Target |
|---|---|
| Caller-stops-speaking to agent-starts-speaking, p50 | < 800 ms |
| Same, p95 | < 1500 ms |
| Booking success rate on calls where the caller wants to book | > 85% |
| Correctly captured phone number and address (after confirmation) | > 98% |
| Unnecessary human transfers | < 10% |
| Safety-critical calls (gas/CO) handled with the scripted protocol | 100% |
| All-in cost per minute (telephony, STT, LLM, TTS) | Track from day one; aim for $0.05-0.10 |

## 3. Tech stack (decisions already made)

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | Agent and backend |
| Real-time orchestration | **Pipecat** (open source) | Handles streaming, VAD, barge-in. Check current docs for the exact API before coding |
| Telephony | **Twilio** (Media Streams over websocket) | Put behind a `Telephony` interface so Telnyx can be swapped in later |
| STT | **Deepgram** streaming | Use keyword boosting with per-tenant vocabulary |
| LLM | Small, fast model behind an `LLMProvider` interface | Enable prompt caching; keep prompts short. Make the model configurable per tenant |
| TTS | **Cartesia** (or another low-latency, mid-priced provider) behind a `TTSProvider` interface | Cache pre-rendered audio for fixed phrases |
| API / backend | FastAPI | Tenant config, webhooks, dashboard API |
| Database | PostgreSQL | SQLAlchemy + Alembic migrations |
| Queue / cache | Redis (only if needed) | Do not add until a real need appears |
| Dashboard | Next.js + Tailwind | Built in a later milestone |
| Packaging | Docker, docker-compose for local dev | Stateless agent containers |
| Hosting (initial) | A VPS or Fly.io | Not Kubernetes. Handle SIGTERM gracefully |
| Calendar (first integration) | Google Calendar API | Then Cal.com and field-service tools such as Jobber / Housecall Pro |

All external providers must sit behind small interfaces so they can be swapped without touching conversation logic.

## 4. Architecture

```
Caller -> Twilio number -> websocket -> Agent service (Pipecat pipeline)
                                          |-- STT (Deepgram)
                                          |-- Conversation manager (state machine + LLM)
                                          |-- TTS (Cartesia) + cached phrase audio
                                          |-- Tools: availability, booking, save_lead,
                                          |          transfer_to_human, send_sms, emergency
                                          '-- Call logger (transcript, latency, cost)
Backend API (FastAPI) <-> Postgres <-> Dashboard (Next.js)
```

**Call start:** look up the tenant by the dialed number, load its config, build the prompt and tool set, and play the greeting (with AI and recording disclosure).

**Hybrid conversation design (important):** Do not let the LLM improvise the whole call. Booking and intake follow a defined state machine with validation at each step. The LLM handles natural language, questions, interruptions, and clarifications around that flow.

## 5. Repository structure

```
/
  README.md
  docker-compose.yml
  .env.example
  /apps
    /agent            # Pipecat pipeline, conversation manager, tools
    /api              # FastAPI: tenants, calls, leads, bookings, webhooks
    /dashboard        # Next.js (later milestone)
  /packages
    /core             # shared models, config schemas, interfaces (Telephony, STT, LLM, TTS, Calendar)
    /verticals
      /hvac           # HVAC prompt template, intents, emergency rules, service catalog defaults
  /evals              # simulated-caller test suite and scoring
  /scripts            # local call simulator, seed data, cost report
  /docs
```

## 6. Data model (initial)

- **tenants:** id, name, timezone, phone_number (inbound), transfer_number, business_hours (json), after_hours_policy, voice_id, llm_model, persona_name, greeting_text, service_area (zip codes or radius), created_at
- **tenant_config:** tenant_id, services (json), service_call_fee (optional), faqs (json), policies (json), vocabulary (list for STT boosting), emergency_rules (json), enabled_tools (list)
- **integrations:** tenant_id, type (google_calendar, etc.), encrypted_credentials, settings
- **calls:** id, tenant_id, from_number, started_at, ended_at, duration_sec, outcome (booked, lead, transferred, message, abandoned, emergency), transcript (json), summary, recording_url (nullable), cost_breakdown (json), latency_stats (json)
- **leads:** id, tenant_id, call_id, name, phone, address, issue_description, system_type, urgency, preferred_time, status
- **bookings:** id, tenant_id, lead_id, calendar_event_id, start_time, end_time, status

Encrypt integration credentials at rest. Never log secrets, full card data, or raw credentials.

## 7. HVAC agent behavior spec

### Call types to handle
1. **Service request:** AC not cooling, no heat, strange noises, leaks, thermostat problems, and so on.
2. **Maintenance / tune-up booking.**
3. **Estimate / new system inquiry:** collect details and book an estimate visit.
4. **Existing appointment:** reschedule, cancel, or ask status.
5. **General questions:** hours, service area, what is covered, brands serviced (from tenant FAQ only).
6. **Emergency:** see below.
7. **Other / unknown:** take a message or transfer.

### Information to collect (service requests)
Full name, callback phone number, service address (confirm ZIP is in the service area), description of the issue, system type if known (AC, furnace, heat pump, boiler), how urgent it is, and preferred time window. Confirm name spelling when unusual, and read the phone number and address back in chunks for a yes.

### Emergency protocol (hardcoded, not LLM-generated)
- If the caller mentions a **gas smell, carbon monoxide alarm, sparking, smoke, or fire**, immediately switch to a scripted safety response: advise them to leave the home, stay away from the equipment, and call 911 and the gas utility as appropriate. Do not troubleshoot. Then notify the business and offer a transfer.
- **Urgent but not life-threatening** cases (no heat in freezing weather, no AC with vulnerable occupants, active water leak) follow the tenant's `emergency_rules`: transfer to the on-call line, or book the earliest slot and flag as urgent.
- The exact phrases and thresholds live in `/packages/verticals/hvac` and are covered by tests.

### Never do
- Quote prices, discounts, or warranty terms that are not in the tenant config.
- Diagnose problems or give repair/safety instructions beyond the emergency script.
- Promise arrival times the calendar does not support.
- Claim to be human. Always disclose that it is an AI assistant, and mention recording if the tenant records calls.

### Fallbacks
If STT confidence is low, the caller is frustrated, a tool fails, or the request is out of scope: apologize briefly, then take a message (name, number, reason) or transfer to a human. Never leave a caller in a dead end.

## 8. Tools (function calling)

| Tool | Purpose | Notes |
|---|---|---|
| `check_availability(date_range, job_type)` | Return open slots | Re-check at booking time |
| `book_appointment(slot, lead_id)` | Create calendar event | Idempotent; verify slot still free; handle timezones |
| `save_lead(fields)` | Persist lead | Validate phone format in code |
| `lookup_existing_appointment(phone)` | Find upcoming bookings | For reschedule/cancel |
| `transfer_to_human(reason)` | Warm transfer to configured number | Fall back to message if nobody answers |
| `send_sms(to, template)` | Confirmation or link to capture email | Transactional only |
| `trigger_emergency_protocol(type)` | Scripted safety flow + owner notification | Bypasses the LLM |

Validate all tool inputs in code (phone numbers, dates, ZIP in service area). Do not rely on the LLM for validation.

## 9. Milestones

Each milestone has acceptance criteria. Do not start the next until the current one passes.

> Detailed per-milestone build instructions, automated checks, and manual human checks live in [`/milestones`](milestones/README.md). Follow the status and gating rules in that README; the summaries below are the short version.

### M0: Foundation
- Monorepo scaffold, Docker and docker-compose, `.env.example`, linting, formatting, pytest setup, and CI.
- Postgres with Alembic migrations for the data model above.
- Provider interfaces in `/packages/core` (Telephony, STT, LLM, TTS, Calendar) with stub implementations.
- **Accept:** `docker-compose up` starts the API and DB; tests run green.

### M1: A call that talks
- Twilio number connected to the agent service over websocket.
- Pipecat pipeline with Deepgram STT, the LLM, and Cartesia TTS. Streaming end to end, barge-in working.
- Greeting with AI disclosure. A single hardcoded tenant is fine here.
- Log per-turn latency and per-call cost.
- **Accept:** a real phone call has a natural back-and-forth; interruptions work; p50 latency is measured and logged.

### M2: Multi-tenant config
- Look up the tenant by dialed number and load the config at call start.
- HVAC prompt template with per-tenant variables (name, hours, services, FAQs, persona).
- STT keyword boosting from tenant vocabulary.
- Seed two fake HVAC tenants with different configs.
- **Accept:** calling each number gives the correct business identity and answers.

### M3: Intake and booking flow
- State machine for service-request intake with validation and read-back confirmation.
- Google Calendar adapter implementing `check_availability` and `book_appointment`.
- Save leads and bookings; send SMS confirmation.
- Timezone correctness and no double-booking (test with concurrent bookings).
- **Accept:** an end-to-end call books an appointment that appears on the calendar, with all captured details correct.

### M4: Safety, fallbacks, and human handoff
- Emergency detection and scripted protocol with unit tests for trigger phrases.
- Transfer to human, message-taking, after-hours policy.
- Fallbacks for low STT confidence, tool failures, and angry callers.
- Provider failover for STT and TTS where feasible.
- **Accept:** a test suite of emergency and failure scenarios passes; safety-critical cases use the scripted protocol 100% of the time.

### M5: Evaluation harness
- `/evals`: LLM-driven simulated callers with varied personas (mumbler, indecisive, off-topic, angry, noisy, changes their mind).
- Scoring for booking success, field accuracy, emergency handling, and policy violations (quoting unknown prices, diagnosing).
- Run evals in CI on any change to prompts, models, or the conversation flow.
- **Accept:** a baseline score is recorded, and regressions fail CI.

### M6: Cost and latency optimization
- Pre-render and cache TTS for fixed phrases (greeting, confirmations, fillers).
- Prompt caching, prompt trimming, and small-model default with escalation.
- Cost report script: cost per call per tenant, broken down by layer.
- **Accept:** measured cost per minute and p95 latency meet the targets in section 2, or gaps are documented.

### M7: Dashboard and onboarding
- Tenant dashboard: call list, transcripts, summaries, leads, bookings, basic metrics, and a knowledge-gap report (questions the agent could not answer).
- Tenant onboarding flow: business info, hours, services, FAQs, calendar connection, phone number assignment.
- Auth and per-tenant data isolation.
- **Accept:** a new test tenant can be onboarded without code changes and sees its own data only.

### M8: Pilot hardening
- Structured logging, error alerting, health checks, graceful shutdown that drains active calls.
- Recording consent and disclosure configuration per tenant and jurisdiction.
- Data retention settings for transcripts and recordings.
- **Accept:** a real pilot with one HVAC business can run with daily transcript review.

## 10. Compliance and safety checklist

- AI disclosure at the start of every call.
- Recording consent: some states and countries require all-party consent, so make the recording disclosure configurable per tenant.
- Store only what is needed; add retention limits; encrypt credentials.
- No outbound marketing messages. SMS is transactional only.
- Do not collect payment card details over the phone in this version.
- The business owns its call data; plan export and deletion.

## 11. Instructions for the Cursor agent

1. Read this whole document first, then propose a short implementation plan for **M0 only** and wait for confirmation if anything is ambiguous.
2. Before using any third-party SDK (Pipecat, Twilio, Deepgram, Cartesia, Google Calendar), check the current official documentation for the exact API. Do not rely on memory, since these change often.
3. Keep provider-specific code inside adapter modules behind the interfaces in `/packages/core`.
4. Write tests with each feature. Emergency handling, validation logic, and booking concurrency must have unit tests.
5. Keep secrets in environment variables only; never commit keys.
6. Prefer simple, boring solutions. Do not add Redis, queues, Kubernetes, or extra services until a measured need exists.
7. Log latency and cost per turn from the first working call.
8. At the end of each milestone, summarize what works, what is untested, and any decisions that need my input.

## 12. Open questions to resolve with the owner

- Which HVAC field-service software should be the first integration after Google Calendar (for example Jobber or Housecall Pro)?
- Pricing model and included minutes per plan, which determines the margin target per minute.
- Which states or countries the first customers operate in (affects recording consent wording).
- Who is the pilot customer, and what are their hours, service area, and on-call procedure?
