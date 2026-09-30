# M3: Intake and booking flow

Status: NOT STARTED

Plan sections to read: 4 (Hybrid conversation design), 6 (leads, bookings, integrations), 7 (Information to collect, Never do), 8 (Tools).

## Goal

A caller with an HVAC problem is walked through a deterministic intake state machine (name, callback number, address, issue, system type, urgency, preferred time) with read-back confirmation, gets offered real open slots from the tenant's Google Calendar, and ends the call with a booked appointment, a saved lead, and an SMS confirmation. No double-booking, correct timezones.

## Prerequisites

- M2 Status is `DONE`.
- Human has created a Google Cloud project, enabled the Calendar API, and provided OAuth credentials (or a service account with domain-wide delegation) for at least one test calendar. Credentials go in `.env` / the encrypted `integrations` row, never in git.
- Twilio number is SMS-capable (or a separate messaging number is configured).

## Scope

In scope:
- Intake state machine in `/packages/verticals/hvac/intake.py` (states, transitions, per-field validators, confirmation steps).
- Integration between the state machine and the LLM: the LLM phrases questions and interprets answers; the state machine decides what is asked next and whether a value is accepted.
- Tools: `check_availability`, `book_appointment`, `save_lead`, `lookup_existing_appointment`, `send_sms`. (`transfer_to_human` and `trigger_emergency_protocol` are M4.)
- `GoogleCalendarAdapter` implementing the `Calendar` interface.
- Twilio SMS adapter for transactional confirmations.
- Lead and booking persistence.
- Handling call types 1-4 from plan section 7 (service request, maintenance, estimate, existing appointment reschedule/cancel).

Out of scope:
- Emergency protocol, transfers, after-hours policy (M4).
- Cal.com, Jobber, Housecall Pro.
- Payment collection (never in this version).

## Agent build instructions

1. **Check current docs.** Google Calendar API v3 (freebusy, events insert/update/delete, timezones), Twilio Messaging API, and the Pipecat function-calling pattern for your LLM adapter. Record versions in `docs/providers.md`.
2. **Intake state machine.** Define the states explicitly (for example `GREETING -> IDENTIFY_INTENT -> COLLECT_NAME -> COLLECT_PHONE -> CONFIRM_PHONE -> COLLECT_ADDRESS -> CONFIRM_ADDRESS -> CHECK_SERVICE_AREA -> COLLECT_ISSUE -> COLLECT_SYSTEM_TYPE -> COLLECT_URGENCY -> COLLECT_TIME_PREF -> OFFER_SLOTS -> CONFIRM_BOOKING -> BOOKED -> WRAP_UP`). Implement as pure Python with no I/O so it is trivially unit-testable. Each state declares: the field being collected, its validator, the confirmation rule, and allowed transitions (including "go back" when the caller corrects a value).
3. **Validators in code, not in the LLM.** Phone: parse with `phonenumbers`, require a valid US/CA number, store E.164. Address: require street, city, ZIP; ZIP must be in `tenant.service_area` (list of ZIPs or radius check). Name: non-empty, flag unusual spellings for a spell-back. Dates/times: parse in the tenant's timezone, reject past times. Reject and re-ask on failure with a short, friendly message.
4. **Read-back confirmation.** Phone numbers are read back in chunks (e.g., "602... 555... 0148"), addresses as street then city/ZIP, and the caller must confirm with a yes before the state advances. A "no" returns to the collect state with the previous value cleared.
5. **LLM integration.** The system prompt now includes a "current step" block rendered from the state machine (what to ask, what has been captured). Use function calling: the LLM calls `submit_field(name, value)`, and the state machine validates. The LLM never decides the next state. Keep the caller able to ask side questions (FAQ) at any step and then be returned to the current step.
6. **Calendar adapter.** `GoogleCalendarAdapter` implements `check_availability(date_range, job_type)` (using freebusy plus tenant business hours and job duration from `tenant_config.services`) and `book_appointment(slot, lead_id)`. Load credentials from the encrypted `integrations` row. All times handled as timezone-aware datetimes in the tenant's timezone; store UTC in the DB.
7. **No double-booking.** `book_appointment` must: re-check the slot is still free immediately before creating the event, use an idempotency key (`call_id + slot`) so a retried tool call does not create two events, and take a per-tenant advisory lock (Postgres `pg_advisory_xact_lock`) around the check-and-book so two concurrent calls cannot both take the same slot. Write a concurrency test that fires N simultaneous bookings for the same slot and asserts exactly one succeeds.
8. **Tools.** Implement `check_availability`, `book_appointment`, `save_lead`, `lookup_existing_appointment(phone)`, `send_sms(to, template)` in `/apps/agent/tools/`. Every tool validates its inputs in code and returns a structured result including a human-readable `speech_hint` the LLM can use. Tool failures return a `failed` result; they never raise into the pipeline.
9. **Slot offering.** Offer at most 2-3 slots at a time in natural language ("tomorrow morning between 8 and 10, or Thursday afternoon 1 to 3"). Windows, not exact minutes, unless the tenant config says otherwise.
10. **Lead and booking persistence.** `save_lead` runs as soon as name + phone are confirmed (so a dropped call still yields a lead) and updates as more fields arrive. `bookings` row is written on successful calendar insert with `calendar_event_id`. Update `calls.outcome` to `booked` or `lead`.
11. **SMS confirmation.** After booking, send one transactional SMS with business name, date/time in the tenant's timezone, and the address. Templates live in `/packages/verticals/hvac/sms_templates.py`. Only send if the caller agreed to receive a text. No marketing content.
12. **Existing appointment flow.** `lookup_existing_appointment(phone)` finds upcoming bookings for the caller; support reschedule (cancel + book) and cancel. Confirm before making changes.
13. **Call summary.** At call end, generate a short summary via the LLM and store in `calls.summary`.
14. **Simulator scripted scenarios.** Extend `simulate_call.py` (or add `/scripts/scenarios/`) with text-based scripted callers (bypass audio; feed text turns) for: happy-path booking, phone number correction, out-of-area ZIP, reschedule. These are the seed of M5.
15. **Tests.** Unit: every validator (valid, invalid, edge cases), every state transition including corrections, slot generation against business hours across a DST boundary, idempotency of `book_appointment`, concurrency test from step 7, SMS template rendering. Integration: scripted happy-path scenario with stubbed calendar results in a lead, a booking, and an SMS call.
16. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0-M2 checks still pass.
- [ ] State machine unit tests cover every state and every transition, including "go back" corrections; coverage on `intake.py` is 100% of lines.
- [ ] Validator tests: at least 10 phone inputs (valid, too short, letters, international), 5 ZIP in/out of area, past and future date parsing across the tenant's DST change.
- [ ] Concurrency test: 10 concurrent `book_appointment` calls for the same slot -> exactly 1 booking, 9 clean "slot taken" results, no exceptions.
- [ ] Idempotency test: the same `call_id + slot` submitted twice creates one calendar event.
- [ ] Scripted happy-path scenario with stub calendar: lead row has all fields, booking row exists, `calls.outcome == "booked"`, `send_sms` called once.
- [ ] Scripted out-of-area scenario: no booking, lead saved with status `out_of_area`, caller told politely.
- [ ] Scripted correction scenario: caller says "no" on phone read-back, gives a new number, final lead has the new number.
- [ ] Scripted reschedule scenario with stub calendar: old event cancelled, new event created, one booking row updated.
- [ ] Real Google Calendar test (run once locally by the agent with the human's test calendar): `check_availability` returns slots consistent with the test calendar; `book_appointment` creates an event visible in the calendar UI; the agent then deletes it. Paste the event ID in the handoff report.
- [ ] Lint, typecheck, CI green.

## Manual checks (human)

- [ ] **End-to-end booking call.** Call the tenant number, describe an AC problem, and go through intake. The agent asks for each field in a natural order, reads your phone number back in chunks, reads your address back, and waits for your yes.
- [ ] Deliberately give a wrong digit and then say "no, it's ..." on read-back. The agent accepts the correction and reads back the corrected number.
- [ ] Give a ZIP outside the service area. The agent says it does not serve that area and offers to take a message; it does not book.
- [ ] Complete a booking. Open the Google Calendar: the event exists at the right local time, with your name, phone, address, and issue in the description.
- [ ] Check the `leads` and `bookings` rows: every field matches what you said.
- [ ] Receive the confirmation SMS. Time, date, and business name are correct and in the right timezone.
- [ ] Call back and ask to reschedule. The agent finds your appointment by your phone number, offers new slots, and the calendar reflects the change.
- [ ] Ask a side question mid-intake ("wait, what are your hours?"). The agent answers and then returns to the field it was collecting.
- [ ] Ask "how much will the repair cost?" The agent does not quote a repair price (it may state the configured service-call fee only).

## Exit criteria

All automated checks pass and the human confirms all manual checks. Set Status to `DONE`. Only then start M4.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Real calendar test event ID (created and deleted):
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
