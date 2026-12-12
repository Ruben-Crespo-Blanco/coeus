# LP06 — model-role routing and context inspection

Prepared: 12 December 2026. Status: implemented and isolated-browser checked on
13 December; user validation pending. See the [verification record](implementation-record.md).
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Let the learner explicitly choose connections for teaching, question creation,
independent checking and visual work. Existing single-connection users retain
today's behavior until they configure a role. Do not assume that a smaller/cheaper
model is adequate, or silently replace a failing model with another paid route.

Show which role/model a task uses, what kinds of context were included and the
estimated context budget. Inspection helps explain a request; it must not expose
answer keys, independent-check solutions, private future teaching or provider secrets.

## Implementation slices

1. **Role contracts.** Define a small application-owned registry: planning, tutoring,
   question authoring, independent checking and visuals. Diagnostics/practice use
   explicit aliases to tutoring/authoring; preloading uses the same content roles
   as foreground work. A role either inherits the current configured connection
   or has a saved provider/model/endpoint override. Credentials remain provider-scoped
   in the existing credential store, with no new account/profile system.
2. **Persistence and migration.** Add versioned `model_role_settings`; resolve a
   non-secret route snapshot when work is admitted. Missing settings inherit the
   legacy route. Capture the effective provider/model/endpoint and route version in
   jobs, generation provenance and usage records. Removing a key blocks that route
   normally; it does not reroute the job. Extend compatible-route credential
   references with an endpoint fingerprint: an override cannot borrow a credential
   saved for a different URL. Reuse the keyring boundary, never serialize a key into
   the route snapshot, and require explicit configuration for an unbound endpoint.
3. **Provider boundary.** Extend the injected provider factory to resolve a role,
   rather than duplicating transport code in each feature. Keep per-call allowances
   on the effective connection, plus a shared optional aggregate allowance across
   roles to prevent the existing single-connection spending expectation being evaded.
   Unknown usage still blocks capped work. No model probing occurs automatically.
4. **Stable recovery.** Resume with the saved route snapshot. An explicit connection
   change creates a new revision/attempt and reuses only compatible checked stages.
   Cache/dedup identities include effective model/endpoint and relevant schema/prompt
   versions. Independent checks remain blind even if author/check roles share a model;
   choosing different models is not represented as a factual correctness guarantee.
5. **Context accounting.** Build a shared request manifest from the actual assembled
   input: roles, source IDs/pages, visible lesson sections, message IDs, summary
   version, estimated input/output reserve and omitted-history categories. Estimates
   are labelled estimates. Preserve complete saved conversations and the current
   summary path; never silently truncate a new question, solution or source span.
6. **Settings/inspection UI.** Extend Connection with inherit/override controls and
   an explicit check for each chosen route. Show role/model on tasks and usage views.
   A task's context inspector is metadata-only for private generation. A teacher
   inspector may show already accessible evidence, never secrets or hidden reasoning.
   Deny inspection during a scored test and enforce the same restriction on APIs.

## Acceptance and regression checks

- Upgrading without role settings yields the same effective connections and no
  additional paid requests. A missing/unsupported role model gives an actionable
  blocked task, without fallback.
- Two routes on one provider reuse its saved key safely; custom endpoint changes
  cannot transmit another endpoint's credentials. Logs/archives/manifests contain no key.
- Authoring/checking use their intended routes while keys and author explanations
  remain absent from blind-check input. Usage caps apply to every effective call.
- A running job retains its route after settings change; duplicate/resumed jobs
  neither double-admit nor reuse incompatible cached material.
- Inspect request manifests against captured synthetic provider inputs. Test active,
  unissued and future assessments for leakage through every inspector field.
- Manually configure an override, inherit again, inspect a tutor request, change a
  model during preparation and recover a blocked route without losing valid work.

## Rollout and success signal

Deliver in Section C before vision-dependent LP07 work and LP04 execution feedback.
No new providers or automatic prompt-compaction system is part of this first plan.
Compare observed quality/latency/cost by role with uncertainty; configurable routing
does not itself establish savings or better teaching.

Starting points: [provider boundary](../../backend/generation/providers.py),
[accounting](../../backend/generation/usage.py), [engine](../../backend/generation/engine.py),
[task registration](../../backend/app.py), [settings](../../backend/static/settings.js).
