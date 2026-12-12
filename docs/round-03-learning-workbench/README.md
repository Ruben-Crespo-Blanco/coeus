# Round 03 — learning workbench implementation plans

Prepared: **12 December 2026**. Status: **implementation in progress**. See the
[implementation and browser record](implementation-record.md). These plans are
separate from the completed and accepted earlier rounds.
Requesting a plan does not mark its proposed feature implemented or user-validated.

## Plans

| ID | Deliverable | Implementation plan |
| --- | --- | --- |
| LP01 | Optional diagnostic probing that tailors teaching without granting credit | [Diagnostic probing](01-diagnostic-probing.md) |
| LP02 | Evidence-linked conceptual connections across accessible material | [Explanatory dependency map](02-explanatory-dependency-map.md) |
| LP03 | Graduated hints and a record of assisted versus unaided reasoning | [Hint ladder](03-hint-ladder.md) |
| LP04 | Open problems, proofs, code and drawings for progress-neutral practice | [Richer neutral practice](04-richer-neutral-practice.md) |
| LP05 | Performance-informed review scheduling, evaluated before activation | [Recall scheduling](05-performance-informed-recall.md) |
| LP06 | Explicit model roles and safe visibility into request context | [Model routing and context](06-model-routing-and-context.md) |
| LP07 | Cited figure crops, annotations and safe interactive demonstrations | [Figures and demonstrations](07-source-figures-and-demonstrations.md) |
| LP08 | Packaged local installation and real-browser regression coverage | [Distribution and browser checks](08-distribution-and-browser-regressions.md) |

Scope, schemas, endpoint names and UI labels below are proposed implementation
contracts. They should be reconciled with the actual code when each section starts,
without silently expanding the product scope.

## Delivery order and manual checkpoints

Keep each feature slice complete before ending work: persist it, expose it in the
UI, test its invariants, record changes, and provide a learner walkthrough. Avoid
starting several unfinished migrations at once. Each section ends with a rendered
browser check and a manual checklist for the user; acceptance is recorded separately.

| Section | Work | Reviewable learner outcome |
| --- | --- | --- |
| A — teaching foundations | LP08 browser-fixture track first; LP01; LP03 | Resume a short diagnostic, receive tailored explanations, request graduated help and retain ordinary objective gates. |
| B — connections and practice | LP02; LP04 text/proof, code-review and drawing slices | Explore accessible connections and practice reasoning without changing scores or exposing hidden content. |
| C — generation and expression | LP06; LP07; LP04 isolated-execution slice | Select role models explicitly and use cited figures/demonstrations; execution is enabled only with a verified isolation boundary. |
| D — retention and delivery | LP05 shadow evaluation and controlled activation; LP08 packaging track | Compare scheduling evidence and install a tested standalone local build without requiring a Python setup. |

LP08 spans Sections A and D because browser regressions should protect the work
before it ships. LP05 may collect eligible observations earlier, but must not
change live due dates before its separate activation checkpoint. No calendar/time
estimate is promised; the order reflects dependencies rather than delivery dates.

## Shared engineering requirements

- Backend authority remains unchanged: deterministic scored tests grant mastery;
  private preparation does not unlock material; study capabilities are unavailable
  during active tests. No diagnostic, map, hint, practice or rating bypass exists.
- Keep code under the current feature owners. Add a small focused module when it
  has independent state/behavior; do not introduce a generic plugin framework.
- All new learner state uses local persistence, explicit versioning and validated
  identifiers. Use transactions, idempotent mutations and bounded payloads. Scope
  records to their course/concept/profile and enforce access on every read/write.
- Each schema change has a pre-upgrade snapshot, restart-safe migration and archive
  compatibility handling. Extend course Trash/restore/purge and archive round trips;
  exclude credentials, machine-specific runtime paths and unsafe executable assets.
- Use durable jobs, retained valid stages, cancellation and existing accounted
  recovery for model work. No request is free because it is diagnostic or practice.
  Do not silently change a selected model or lower validation to finish a task.
- Default model routes continue using today's connection until LP06 is configured.
  Existing courses, tests, drafts, notes and provider setup remain usable on upgrade.
- Tests use synthetic providers and isolated profiles. Production records and paid
  calls are excluded from development verification unless separately requested.
- Preserve source citations and uncertainty. Assistance metadata records interaction,
  not a permanent ability label. No empirical learning improvement is assumed.
- Every delivered slice adds a changelog entry and a manual-check record, including
  known limitations and the actual browsers/devices/providers checked.

## Completion rule

A plan is complete only when its listed slices are implemented, migration/recovery
paths pass, the learner-facing checks pass, and remaining limitations are recorded.
Shadow-mode scheduling is an independently reviewable milestone, not proof that
the replacement scheduler is ready. Packaging a build is not permission to publish
it or to install/update software on the user's machine automatically.

Existing references: [specification](../specification.md),
[backend ownership](../../backend/README.md),
[accepted work](../acceptance-2026-12-12.md).
