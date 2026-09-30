# M2: Multi-tenant config

Status: NOT STARTED

Plan sections to read: 4 (Call start), 6 (Data model), 7 (Call types, General questions from FAQ only), 3 (STT keyword boosting).

## Goal

Remove the hardcoded tenant. At call start the agent looks up the tenant by the dialed number, loads its config from Postgres, renders the HVAC prompt template with that tenant's variables, boosts STT with the tenant's vocabulary, and speaks the tenant's greeting. Two seeded fake HVAC tenants on two different numbers behave as two different businesses.

## Prerequisites

- M1 Status is `DONE`.
- A second Twilio phone number (or the ability to test tenant routing with the simulator plus one real number).

## Scope

In scope:
- Tenant lookup by `To` number at call start; fail safely if no tenant matches.
- `TenantConfig` loading (from `tenants` + `tenant_config`) into a typed object.
- HVAC prompt template in `/packages/verticals/hvac/prompt.py` (or `.jinja`) with variables: persona name, business name, hours, services, service area, FAQs, policies, after-hours policy, disclosure text.
- Per-tenant `voice_id`, `llm_model`, `greeting_text`.
- Deepgram keyword boosting from `tenant_config.vocabulary`.
- Seed script creating two fake tenants with clearly different configs.
- Minimal FastAPI CRUD for tenants and tenant_config (internal, API-key protected) so seeds and future onboarding have an interface.

Out of scope:
- Tools, booking, leads (M3).
- Dashboard or self-serve onboarding UI (M7).
- Auth beyond a single internal API key (M7).

## Agent build instructions

1. **Tenant repository.** Add `get_tenant_by_phone_number(number)` and `get_tenant_config(tenant_id)` data-access functions. Normalize numbers to E.164 before lookup. Return a single `LoadedTenant` object containing everything the pipeline needs.
2. **Call-start hook.** In the Twilio webhook / websocket start handler, read the dialed number (`To`), look up the tenant, and attach it to the call session. If no tenant matches, respond with a short neutral message ("This number is not configured. Goodbye.") and hang up; log a warning with the number. Never fall back to a default tenant.
3. **Prompt template.** Create the HVAC system prompt template in `/packages/verticals/hvac/`. It must:
   - Introduce the persona and business.
   - Include business hours, service area, and the services list.
   - Include FAQs verbatim and instruct the model to answer general questions **only** from those FAQs; otherwise say it does not know and offer to take a message.
   - Include the full "Never do" list from plan section 7.
   - Keep the rendered prompt short (target under ~1,500 tokens for a typical tenant). Add a test that measures token count for the seeded tenants and fails above a threshold.
   - Put stable content first and tenant-variable content last so prompt caching works.
4. **Per-tenant model, voice, greeting.** Pass `tenant.llm_model` to the LLM adapter, `tenant.voice_id` to the TTS adapter, and speak `tenant.greeting_text` (with disclosure appended if the greeting text does not already contain it; add a helper that checks).
5. **STT boosting.** Pass `tenant_config.vocabulary` to the Deepgram adapter's keyword parameter. Include HVAC defaults from `/packages/verticals/hvac/vocabulary.py` (brand names, "heat pump", "condenser", "capacitor", "thermostat", etc.) merged with the tenant list.
6. **Seed script.** `/scripts/seed_tenants.py` creates two tenants, for example:
   - "Desert Air Comfort" (Phoenix, America/Phoenix, 24/7 emergency, persona "Sam", services include AC repair and tune-ups, FAQ about brands serviced).
   - "North Star Heating" (Minneapolis, America/Chicago, Mon-Fri 7-6, after-hours message-taking, persona "Jordan", services include furnace repair and boilers, different service-call fee wording).
   The script is idempotent and reads phone numbers from env vars so it works with any Twilio numbers.
7. **Internal API.** `POST/GET/PUT /internal/tenants` and `/internal/tenants/{id}/config` protected by an `INTERNAL_API_KEY` header. Validate bodies with the M0 Pydantic schemas.
8. **Simulator update.** `simulate_call.py` accepts a `--to` number so tenant routing can be tested without two real phones.
9. **Tests.** Unit: number normalization, tenant lookup hit/miss, prompt rendering for both seeded tenants (snapshot tests), disclosure-append helper, vocabulary merge, prompt token budget. Integration: simulator with `--to` for each seeded number returns the correct greeting text (stub TTS returns text so it can be asserted).
10. Fill in the **Handoff report**.

## Automated checks (agent must pass)

- [ ] All M0 and M1 checks still pass.
- [ ] Seed script runs twice without error and results in exactly two tenants.
- [ ] Simulator call to tenant A's number logs tenant A's greeting; to tenant B's number logs tenant B's greeting; to an unknown number logs the "not configured" message and no `calls` row with a null tenant is created.
- [ ] Prompt snapshot tests pass for both tenants and rendered prompts are under the token budget.
- [ ] Rendered prompt for each tenant contains that tenant's FAQs and does not contain the other tenant's name.
- [ ] Deepgram adapter test asserts keywords are passed through (mock the client).
- [ ] Internal API rejects requests without the API key (401) and accepts valid ones.
- [ ] Lint, typecheck, CI green.

## Manual checks (human)

- [ ] **Call tenant A's number.** The greeting names the correct business and persona. Ask "what are your hours?" and "do you service Trane units?" The answers match tenant A's config exactly.
- [ ] **Call tenant B's number** (or run the simulator with `--to` and read the transcript). Same questions produce tenant B's answers, which differ from tenant A's.
- [ ] Ask each tenant a question that is **not** in its FAQ (e.g., "do you do duct cleaning?" if it is not listed). The agent says it does not have that information and offers to take a message; it does not invent an answer.
- [ ] Ask "how much is a service call?" For the tenant with a configured fee, it states the configured fee. For the other, it does not quote a number.
- [ ] Say a few HVAC brand names and technical terms from the vocabulary list. Check the transcript spells them correctly more often than in M1.
- [ ] Confirm the two tenants use audibly different voices.

## Exit criteria

All automated checks pass and the human confirms all manual checks. Set Status to `DONE`. Only then start M3.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Rendered prompt token counts for tenant A / tenant B:
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
