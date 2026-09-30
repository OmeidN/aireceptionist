# M7: Dashboard and onboarding

Status: NOT STARTED

Plan sections to read: 2 (Goals: dashboard), 3 (Dashboard: Next.js + Tailwind), 6 (Data model), 9 (M7), 10 (Compliance: business owns its data).

## Goal

A tenant-facing web dashboard (Next.js + Tailwind) showing calls, transcripts, summaries, leads, bookings, basic metrics, and a knowledge-gap report. A self-serve onboarding flow that lets a new HVAC business be set up (info, hours, services, FAQs, calendar connection, phone number) with no code changes. Auth and strict per-tenant data isolation.

## Prerequisites

- M6 Status is `DONE`.
- Decision from the owner on auth approach (see Decisions below; default is email magic-link or a hosted auth provider with a free tier). Record the decision in the handoff report.
- A pool of Twilio numbers available to assign, or documented manual assignment for now.

## Scope

In scope:
- `/apps/dashboard` Next.js app with Tailwind.
- Auth: tenant users log in; every API request is scoped to the user's tenant. Internal/admin role for the operator (you) to see all tenants.
- Dashboard API in `/apps/api`: authenticated, tenant-scoped endpoints for calls (list, detail with transcript and summary), leads, bookings, metrics, knowledge gaps, tenant settings, onboarding steps.
- Knowledge-gap report: questions the agent could not answer from FAQ (collect these during calls starting now, via a `knowledge_gaps` table or a field on `calls`).
- Onboarding wizard: business info, timezone, hours, after-hours policy, services and durations, service-call fee, service area ZIPs, FAQs, persona/greeting, voice selection, transfer/notify numbers, emergency rules, Google Calendar OAuth connection, phone number assignment.
- Basic metrics: calls per day, outcomes breakdown, booking rate, average duration, p50 latency, cost per minute (from M6 data).
- Export: CSV export of calls and leads per tenant (plan section 10: the business owns its data).

Out of scope:
- Billing, plans, or payments.
- Recording playback (recording storage and retention are M8; show `recording_url` if present but do not build storage here).
- Cal.com / Jobber / Housecall Pro connectors.
- Mobile app.

## Agent build instructions

1. **Check current docs.** Next.js (App Router), Tailwind, the chosen auth solution, and Google OAuth consent flow for Calendar (scopes, refresh tokens, verification requirements for external users).
2. **Auth model.** Add `users` (id, email, tenant_id, role in `owner|staff|admin`, created_at) and session handling. Admin role can switch tenant context; all others are locked to their `tenant_id`. Never accept `tenant_id` from the client for data queries; derive it from the session.
3. **Tenant-scoped data access.** Every dashboard API query goes through a repository layer that takes `tenant_id` from the authenticated principal. Add a lint-style test that greps API route handlers for direct model queries missing a tenant filter, or enforce via a required `TenantScope` dependency. Consider Postgres row-level security as a second layer; document whether it is enabled.
4. **Dashboard API endpoints.** `GET /calls`, `GET /calls/{id}`, `GET /leads`, `PATCH /leads/{id}` (status), `GET /bookings`, `GET /metrics?from&to`, `GET /knowledge-gaps`, `GET /export/calls.csv`, `GET /export/leads.csv`, `GET/PUT /settings`, onboarding endpoints. Paginate lists. Redact nothing the tenant owns, but never return `encrypted_credentials`.
5. **Knowledge-gap capture.** In the agent, when the FAQ lookup misses or the model answers "I don't have that information", write a `knowledge_gaps` row (tenant_id, call_id, question text, timestamp). The dashboard groups similar questions (simple normalization; no ML) and shows counts so the owner can add FAQs.
6. **Dashboard UI.** Pages: Login; Overview (metrics cards, calls per day chart, outcomes donut); Calls (table with filters by outcome/date, detail drawer with transcript, summary, latency and cost); Leads (table, status update, click to call/copy phone); Bookings (list with calendar links); Knowledge gaps; Settings (all tenant config editable with validation matching the M0 schemas); Onboarding wizard for new tenants. Keep it plain and fast; Tailwind defaults are fine.
7. **Onboarding wizard.** Multi-step form that creates the tenant and config, then: connects Google Calendar via OAuth and stores the refresh token encrypted in `integrations`; assigns a phone number (from a configured pool via the Twilio API, or shows instructions and a field to paste one if the pool is empty); lets the owner pick a voice (play sample audio); and finishes with a "Call your number to test it" screen. Every step validates server-side. A tenant created via the wizard must be immediately callable with no code changes.
8. **Settings changes take effect live.** The agent loads tenant config at call start (M2), so edits apply to the next call. Add a "last updated" indicator and, after saving, run the M2 prompt token-budget check server-side and warn if the FAQs push the prompt too long.
9. **Voice samples.** Pre-render a fixed sample sentence per available voice (reuse M6 cache tooling) and serve them in the wizard.
10. **Admin view.** Admin can list all tenants, impersonate a tenant read-only, and see cross-tenant cost and latency (from M6 reports).
11. **Security basics.** CSRF protection, secure cookies, rate limiting on auth endpoints, input validation on every endpoint, CORS locked to the dashboard origin. No secrets in the Next.js client bundle.
12. **Tests.** Backend: isolation tests that log in as tenant A and request every endpoint with tenant B's IDs (expect 404/403, never data); auth tests; onboarding creates a callable tenant (run the simulator against the new number); export CSV content matches DB. Frontend: component tests for the transcript view and the onboarding validation; one end-to-end test (Playwright) that completes onboarding with a stubbed OAuth and lands on the test screen.
13. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0-M6 checks still pass.
- [ ] Isolation test suite: for every tenant-scoped endpoint, tenant A cannot read or modify tenant B's rows by ID or by filter; 0 failures.
- [ ] Unauthenticated requests to every dashboard endpoint return 401.
- [ ] `encrypted_credentials` never appears in any API response (test scans all responses).
- [ ] Onboarding e2e: create a tenant via the API/wizard flow with stubbed OAuth and a test phone number, then run the M1 simulator against that number; the correct greeting is returned and a `calls` row is written with the new tenant_id.
- [ ] Knowledge-gap rows are written when a scripted caller asks an unanswerable question (scenario test), and appear in `GET /knowledge-gaps`.
- [ ] CSV export test: row count and key fields match the DB for a seeded tenant.
- [ ] Settings PUT with an invalid config (bad ZIP, malformed hours) is rejected with a clear 422 message.
- [ ] `next build` succeeds; Next.js client bundle contains no server secrets (grep the build output for env var names marked server-only).
- [ ] Playwright e2e onboarding test passes in CI.
- [ ] Lint (Python and TypeScript), typecheck (mypy and tsc), CI green.

## Manual checks (human)

- [ ] **Onboard a brand-new fake tenant using only the wizard** (no DB edits, no code). Connect a real Google Calendar via OAuth. Assign a number. Reach the "call to test" screen.
- [ ] Call the new tenant's number. Greeting, hours, FAQs, and voice match what you entered. Book an appointment; it appears on the calendar you connected.
- [ ] Log in as the new tenant. The Overview, Calls, Leads, and Bookings pages show only this tenant's data. The call you just made appears with a readable transcript and summary.
- [ ] Log in as tenant A from M2. Confirm you cannot see the new tenant's calls, and try changing the tenant ID in the URL of a call detail page. You must get a not-found or forbidden page.
- [ ] Ask the agent something not in the FAQ on a test call, then check the Knowledge gaps page lists the question.
- [ ] Edit an FAQ in Settings and call again. The agent uses the new answer without any redeploy.
- [ ] Export calls and leads to CSV and open them. Columns are readable and the data is correct.
- [ ] Log in as admin. Confirm you can see all tenants and cross-tenant cost/latency.
- [ ] Try the dashboard on a phone browser. It should be usable (not perfect) for checking leads.

## Exit criteria

All automated checks pass and the human confirms all manual checks. Set Status to `DONE`. Only then start M8.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Auth approach chosen and why:
- Row-level security enabled? (yes/no and reasoning):
- Phone number assignment method (pool via API / manual):
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
