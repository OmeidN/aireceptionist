# M8: Pilot hardening

Status: NOT STARTED

Plan sections to read: 3 (Hosting: VPS or Fly.io, handle SIGTERM), 9 (M8), 10 (Compliance and safety checklist), 12 (Open questions: pilot customer, states of operation).

## Goal

The system can run a real pilot with one HVAC business: deployed on a VPS or Fly.io, with structured logging, error alerting, health checks, graceful shutdown that drains active calls, per-tenant and per-jurisdiction recording consent and disclosure configuration, data retention for transcripts and recordings, and a daily transcript review routine.

## Prerequisites

- M7 Status is `DONE`.
- Owner has answered from plan section 12: who the pilot customer is; their hours, service area, on-call procedure; which state(s) they operate in (determines recording consent wording). If not yet answered, the agent completes everything else and lists these as blockers for the go-live check.
- A hosting account (Fly.io or a VPS), a domain or subdomain, and an error-alerting destination (email, Slack webhook, or a hosted error tracker's free tier).

## Scope

In scope:
- Production deployment: Dockerized agent and API on Fly.io or a VPS with TLS, environment-based config, and a deploy script or CI job. Stateless agent containers.
- Structured JSON logging everywhere with request/call IDs; log levels configurable; no secrets or full PII in logs beyond what is necessary (mask phone numbers in logs, keep them in the DB).
- Health checks: `/health` (liveness) and `/ready` (readiness: DB reachable, providers reachable or degraded flag). Fly/VPS health check configured.
- Error alerting: unhandled exceptions, provider failovers, emergency protocol triggers, transfer failures, and call error rate over a threshold all produce alerts.
- Graceful shutdown: on SIGTERM, stop accepting new calls (readiness fails), let active calls finish up to a drain timeout (e.g., 10 minutes), then exit. Twilio webhook routes new calls to healthy instances during deploys.
- Recording: optional per tenant. If enabled, store recordings (Twilio recording or pipeline-side) in object storage, set `recording_url`, and require the disclosure line. `disclosure_text` per tenant, with defaults per jurisdiction (one-party vs all-party consent states) in `/packages/core/compliance/`.
- Data retention: per-tenant settings for transcript and recording retention days; a scheduled job that deletes or redacts past retention; export and full-delete endpoints for a tenant (plan section 10).
- Backups: automated Postgres backups and a documented, tested restore.
- Daily transcript review: an admin page or emailed digest listing yesterday's calls with outcome, summary, flags (emergency, transfer failed, fallback triggered, knowledge gap), and a link to each transcript.
- Runbook in `/docs/runbook.md`.

Out of scope:
- Kubernetes, multi-region, autoscaling beyond what Fly/VPS offers natively.
- Billing.
- New integrations.

## Agent build instructions

1. **Check current docs.** Fly.io (or chosen VPS tooling) for health checks, signal handling, rolling deploys, secrets, volumes; Twilio recording APIs and dual-channel recording; object storage SDK if used.
2. **Structured logging.** Use one logging setup (e.g., `structlog`) across agent and API. Every log line includes `service`, `env`, `tenant_id`, `call_id` (when applicable), `request_id`. Mask phone numbers to last 4 digits in logs. Add a test that logs a fake call and asserts no full E.164 number or credential appears.
3. **Health and readiness.** `/health` returns 200 if the process is alive. `/ready` returns 200 only when DB is reachable and the process is not draining; include a `providers` map with `ok|degraded` from a lightweight cached check (never call paid APIs on every probe).
4. **Graceful shutdown.** On SIGTERM: set `draining = true` (readiness fails), stop accepting new websocket connections (respond to the Twilio webhook with a redirect/TwiML to another instance or a brief "please call back" only as a last resort), wait until active calls reach zero or `DRAIN_TIMEOUT_SEC` elapses, then close. Write a test that starts the agent with a fake active call, sends SIGTERM, and asserts the process waits for the call to end before exiting.
5. **Deployment.** Fly.io `fly.toml` (or a VPS `docker-compose.prod.yml` plus Caddy/nginx for TLS) for `api` and `agent`, managed or self-hosted Postgres with automated backups, secrets via the platform's secret store. A `deploy` CI job on the main branch that runs tests and evals first. Document rollback.
6. **Error alerting.** Integrate an error tracker (free tier) or a simple alerting module that posts to a webhook/email. Alerts for: unhandled exception; provider failover event; emergency protocol trigger (always alert the operator, in addition to the tenant SMS); transfer failure; call error rate > X% over 15 minutes; readiness failing > 2 minutes. Add a `scripts/test_alert.py` that fires a test alert.
7. **Recording and consent.** Add `records_calls`, `recording_mode` (`none|twilio|pipeline`), `disclosure_text`, and `jurisdiction` to tenant config. In `/packages/core/compliance/consent.py`, define default disclosure text for one-party and all-party consent jurisdictions, with the list of all-party US states maintained as data. When `records_calls` is true, the greeting **must** include the recording disclosure (M2 helper enforces). Store recordings in object storage with tenant-scoped paths; set `recording_url`; the dashboard shows a player. Encrypt at rest (storage-level).
8. **Data retention.** Tenant settings: `transcript_retention_days`, `recording_retention_days` (defaults: 365 and 90; configurable minimums documented). A scheduled job (cron on the VPS, Fly machine schedule, or an APScheduler process) redacts transcripts and deletes recordings past retention and logs what it did. Add `POST /settings/export` (zip of CSVs plus transcripts) and `POST /settings/delete-all-data` (two-step confirmation, admin-approval optional) endpoints.
9. **Backups and restore.** Configure automated daily Postgres backups. Write `docs/restore.md` and actually perform a restore into a scratch database once; record the date and duration.
10. **Daily review digest.** An admin page `Review` listing the previous day's calls for all (or a selected) tenant with flags, plus an optional emailed digest at a configured hour. Flags come from `calls.outcome`, fallback and failover log events (store them on the call as `flags` JSON at call end), and knowledge-gap rows.
11. **Pilot tenant setup.** Using the M7 wizard, onboard the real pilot customer (or a placeholder if not yet known) with their actual hours, service area, transfer/on-call numbers, emergency rules, and jurisdiction. Do not commit any of their data to the repo.
12. **Load sanity check.** Run 5-10 concurrent simulator calls against the deployed environment for 5 minutes. Record CPU/memory, error count, and p95 latency. Document the observed capacity per instance.
13. **Runbook.** `/docs/runbook.md`: how to deploy and roll back, how to read logs, what each alert means and what to do, how to add a tenant, how to rotate provider keys, how to restore from backup, how to handle a caller complaint or a data deletion request.
14. **Tests.** Unit: consent defaults per jurisdiction, disclosure enforcement, retention job selection logic (fake clock), phone masking in logs, readiness state machine. Integration: SIGTERM drain test, alert test against a fake webhook, retention job against seeded old rows.
15. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0-M7 checks still pass, including the M5 eval suite against the committed baseline.
- [ ] Log-scan test: no full phone numbers, API keys, or credentials appear in logs from a scripted call.
- [ ] `/ready` returns 503 when the DB is unreachable (test with a bad DSN) and when draining.
- [ ] SIGTERM drain test passes: process waits for the active fake call, then exits 0 within `DRAIN_TIMEOUT_SEC`.
- [ ] Deploy job runs tests and evals before deploying; a failing eval blocks the deploy (verify with a scratch branch).
- [ ] Deployed `/health` and `/ready` return 200 over TLS on the production URL.
- [ ] Test alert fires and arrives at the configured destination (`scripts/test_alert.py`; paste a redacted screenshot or log line in the handoff).
- [ ] Recording enabled on a test tenant: greeting includes the disclosure (test), recording is stored with a tenant-scoped path and `recording_url` is set after a simulator call.
- [ ] Recording disabled: no recording is created and the disclosure is absent (unless the tenant's `disclosure_text` includes it).
- [ ] Consent tests: all-party state defaults include the recording disclosure text; one-party defaults still include the AI disclosure.
- [ ] Retention job test: rows older than retention are redacted/deleted, newer rows untouched, and a log line lists counts.
- [ ] Export endpoint produces a zip with CSVs and transcripts for the tenant only; delete-all endpoint removes the tenant's calls, leads, bookings, recordings, and knowledge gaps (verify by counting rows after).
- [ ] Backup exists for the production DB and a restore was performed into a scratch DB (date recorded in `docs/restore.md`).
- [ ] Load sanity check: 5-10 concurrent simulator calls for 5 minutes with 0 unhandled errors; p95 latency and resource usage recorded.
- [ ] Rolling deploy test: trigger a deploy while a simulator call is active; the call completes without audio loss (check the transcript and logs for the drain).
- [ ] Lint, typecheck, CI green.

## Manual checks (human)

- [ ] **Deploy-time call.** Start a real call to the pilot number, then trigger a deploy while talking. The call continues without interruption.
- [ ] **Recording and disclosure.** With recording on, call and confirm the greeting includes the recording disclosure in the wording appropriate to the pilot's state. Play the recording back from the dashboard; both sides are audible.
- [ ] With recording off, call and confirm the recording disclosure is absent but the AI disclosure is still present.
- [ ] **Alerts.** Trigger the emergency protocol on a test call (say "I smell gas"). You receive the operator alert and the tenant SMS.
- [ ] Kill a provider key temporarily (e.g., invalid Deepgram key in staging) and call. Failover or graceful degradation happens and you receive an alert. Restore the key.
- [ ] **Daily review.** Open the Review page the morning after a day of test calls. Every call is listed with the correct flags, and each transcript opens.
- [ ] **Retention.** Set a test tenant's recording retention to 0 days, run the job, and confirm the recording is gone and the transcript is redacted per settings. Restore.
- [ ] **Data deletion.** On a throwaway tenant, run export, then delete-all. Confirm the export zip is complete and the tenant's data is gone from the dashboard and DB.
- [ ] **Runbook walkthrough.** Read `docs/runbook.md` and perform a rollback and a key rotation following only the doc.
- [ ] **Pilot go/no-go.** Confirm the pilot tenant's config (hours, service area, on-call procedure, emergency rules, jurisdiction) with the pilot customer. Confirm you have a daily transcript review slot on your calendar for the first two weeks. Decide go/no-go and record it in the handoff report.

## Exit criteria

All automated checks pass, the human confirms all manual checks, and the go/no-go decision is recorded. Set Status to `DONE`. The pilot may begin. Post-pilot changes should be planned as new milestones (M9+) using the same format.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Production URL(s) and hosting platform:
- Observed capacity per instance (concurrent calls, p95, CPU/mem):
- Backup schedule and last restore test date:
- Pilot tenant configured? (yes/no; blockers):
- Go/no-go decision and date:
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
