# Backend simplification plan

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Prepared and implemented: 12 December 2026. Status: all four stages implemented;
the refactor is done and user-accepted on 12 December 2026.

## Implementation record

All four stages are complete in the destination layout below. The retired
`backend/src` tree and historical route factories have been removed. The practical
entry-point guide is [backend navigation](../../backend/README.md).

1. **Foundation and HTTP:** extracted five feature routers plus shared HTTP
   boundaries. The application module is 155 lines, with a 121-line assembly
   function, compared with 498/453 before. Database/runtime/policy primitives no
   longer import feature workflows.
2. **Assessment:** preparation owns Begin test, inventory, unused-form lookup,
   preloading and atomic form consumption. Questions own both lesson and fresh-form
   authorship and a shared blind-check/repair loop. Publication of checked versions
   and their preparation manifest remains one transaction. Attempts own immutable
   question snapshots and deterministic grading; progress owns mastery/recall
   updates. Fresh-bank generation is 145 lines versus the former 324-line operation.
3. **Generation:** structured parsing and bounded output repair moved into the
   engine. The scheduler owns queue/retry state and calls explicitly registered
   feature functions. Its small `JobHandler` record declares lifecycle differences;
   feature code owns tutor cancellation and legacy-test startup recovery. Provider
   factories receive settings mappings rather than fabricated HTTP requests.
4. **Learning and cleanup:** consolidated import/planning, lessons/remediation,
   progress/gaps, notes/drafts, materials and reference lookup under their owners.
   Named plan-validation, PDF-retention and concept-publication functions reduced
   `create_course` from 262 to 142 lines. Public lesson opening and private
   preparation now have separate entry points. Saved-state owners expose cleanup
   functions coordinated by archives in one transaction. Updated the launcher,
   existing tests and documentation; no old-module forwarders remain.

There are 31 substantive Python modules versus 39 before, including application
and configuration. A one-time static import review found no remaining backend
cycles, including function-local imports. Prompt text, cache serialization,
stage/schema names, SQLite/archive formats and credential scope were preserved;
no data migration or paid model call was introduced.

Verification reuses the existing backend and frontend suites, lint and formatting.
No tests, dependencies or permanent checking framework were added for this
refactor. Validation results are recorded in the [changelog](../../CHANGELOG.md).

The remaining sections retain the original rationale and implementation guidance.

## Recommendation

Keep one FastAPI application and SQLite database. Reorganize the backend around
the workflows a maintainer needs to understand, consolidate code that owns the
same responsibility, and make dependencies point in a clear direction.

The main improvement should be the ability to follow a feature in a few predictable
places. Reducing the number of files helps, but combining unrelated code into a
large file would leave the underlying problem intact. Keep small files when their
purpose is distinct, such as configuration and application errors.

This is a readability refactor. The deliverable is simpler production code and a
short navigation guide. Additional tests, validation layers, dependencies and CI
rules are not part of this proposal.

The recommended order is:

1. Make application setup and API ownership obvious.
2. Bring assessment preparation, questions and attempts under clear owners.
3. Simplify the generation engine and durable worker.
4. Consolidate the remaining learning/material workflows and remove the old tree.

## Baseline before implementation

The baseline below includes the recent, uncommitted assessment and preloading
changes. It records the working files before this refactor, rather than only the
last commit. Paths in this baseline and the consolidation map are historical.

| Finding | Evidence | Why it makes changes difficult |
| --- | --- | --- |
| Features share a flat implementation directory | 42 backend Python files, including 39 nonempty files; 37 nonempty files are under `backend/src` | Names do not establish which feature owns an operation. |
| Application setup contains much of the HTTP application | `backend/app.py` has 498 lines; `create_app` occupies 453 lines including nested handlers | Finding an endpoint requires looking both inside the factory and across four other route modules. |
| Route boundaries reflect development history | `section_one.py` mixes drafts, lessons, generation jobs, test start, preloading, Trash and backups; `study_api.py` mixes gaps, usage, provider checks and PDF operations | A feature's routes are scattered across files with unrelated names. |
| Assessment ownership is split | `learning.py`, `assessment.py`, `fresh_tests.py`, `assessment_recovery.py`, `preloading.py` and exam methods on `JobManager` participate | Understanding Begin test requires following both the worker and several overlapping assessment modules. |
| Infrastructure and feature code depend on each other | Static imports, including function-local imports, form one mutually reachable group of 13 modules | Local imports avoid some import-time failures, but do not make ownership clear. |
| Individual functions also contain too much workflow detail | `prepare_alternatives` is 324 lines; `create_course` is 262 lines | Reducing file count alone would not make these functions easy to read. |
| Basic helpers pull in feature modules | Database initialization imports `course_fingerprint` from `memory.py`; many features import `curriculum.now` | Unrelated changes become connected through utility dependencies. |
| Some boundaries already make sense | Tutor, notebook, visuals, provider transport, archives and usage have recognizable responsibilities | Preserve these responsibilities while improving naming and placement. |

The 13-module dependency group contains `assessment`, `assessment_recovery`,
`curriculum`, `database`, `evidence`, `fresh_tests`, `generation_recovery`,
`learning`, `learning_support`, `memory`, `planning`, `sources` and `usage`.
This is one dependency group, not a claim that there are 13 distinct cycles or
that every import runs at module initialization.

## Implemented structure

Use a shallow structure with four named areas. Avoid repeating `service`,
`repository`, `manager` and `models` directories under every feature.

```text
backend/
  app.py                     Application construction, lifecycle and registration
  config.py                  Local application settings
  database.py                SQLite setup, migrations and serialization helpers
  errors.py                  Shared application exceptions
  runtime.py                 Logging, process lock, clock and work-context hooks
  schemas.py                 Shared validated course/lesson/question contracts
  policy.py                  Access, prerequisite, scope and active-test rules
  materials.py               PDF/source evidence, citations and reference lookup
  archives.py                Backup, restore, Trash and permanent deletion

  api/
    http.py                  Shared request dependencies, middleware and errors
    courses.py               Imports, course library and course structure
    study.py                 Lessons, tutor, notes, gaps, references and visuals
    assessments.py           Tests, practice, reports and evaluation endpoints
    settings.py              Provider preferences, credentials and usage settings
    library.py               Backups, Trash and application/job diagnostics

  learning/
    courses.py               Import preparation, batched planning, course creation
    lessons.py               Preparing/opening lessons and targeted remediation
    tutor.py                 Saved discussion, understanding and optional research
    progress.py              Progress, assessed gaps, review queue and recall policy
    workspace.py             Course notes, bookmarks, drafts and reading position
    visuals.py               Source illustrations and generated visual explanations

  assessment/
    attempts.py              Issuance, exact-set grading, submission and leaving
    items.py                 Checked question versions, coverage and selection
    questions.py             Authoring, independent audit and targeted replacement
    preparation.py           Ready inventory, Begin test and bounded preloading
    reviews.py               Learner reports and independently verified revisions
    evaluation.py            Held-out evaluation forms and study-time observations

  generation/
    engine.py                Structured generation, validated cache and repair calls
    jobs.py                  Durable scheduling, retries, cancellation and dispatch
    providers.py             Provider transport, selection and credential handling
    usage.py                 Usage accounting and spending allowances
```

This suggests approximately 31 substantive modules instead of 39. The count is a
guide, not a quota. Package initializers should stay empty. Remove the old `src`
layout and its unused `routers` package as the migration finishes; do not retain
a second permanent tree of forwarding modules.

`schemas.py` is for contracts shared across workflows. Feature-specific inputs can
remain in their owning module, such as visual specifications in `visuals.py` and
usage preferences in `usage.py`. A tiny separate schema file for each feature is
unnecessary.

## Concrete consolidation map

| Current source | Destination and change |
| --- | --- |
| `app.py` and route handlers in `section_one.py`, `quality_api.py`, `study_api.py`, `library_api.py` | Redistribute handlers across the five API feature files. Move repeated request/provider setup into `api/http.py`. Keep `app.py` for composition and registration. |
| `curriculum.py`: course creation; `planning.py`; `imports.py` | `learning/courses.py`: one readable import-to-plan workflow with its batching helpers. |
| `curriculum.py`: lessons and remediation; teaching-text/content-load helpers from `pedagogy.py` | `learning/lessons.py`: one owner for preparing and opening lesson content. |
| `get_concept`, `require_unlocked`, `select_scope`, `require_study_access`, currently spread across curriculum/learning/pedagogy | `policy.py`: shared access and scope rules with no generation imports. |
| `learning.py`: course progress, next step and dashboard; `learning_support.py` | `learning/progress.py`: progress, gap evidence, recall and review recommendations together. |
| `learning.py`: attempt presentation, issuance, grading, active attempt and leaving | `assessment/attempts.py`: one owner for the assessment session and its deterministic result. |
| `assessment.py`: question versions, coverage, duplicate checks and selection | `assessment/items.py`: checked-item operations with no model calls. |
| `assessment.py`: generation; `assessment_recovery.py`; duplicated lesson-bank author/audit/repair code in `curriculum.py` | `assessment/questions.py`: one question-generation pipeline, with explicit differences between initial lesson banks and fresh scored forms. |
| `fresh_tests.py`; `preloading.py`; `JobManager.request_exam`, `begin_exam`, `issue_exam` | `assessment/preparation.py`: inventory, unused-form reuse, requested start, and preparation ahead owned together. Practice-bank reads also belong here beside exposure/preparation reads. |
| `corrections.py` | `assessment/reviews.py`: retain the meaningful separation between user reports and authoritative changes. |
| `evaluation.py` | `assessment/evaluation.py`: retain held-out forms, consent and timing separately from ordinary scored/practice attempts. |
| `sources.py`; `evidence.py`; `external_references.py` | `materials.py`: consolidate evidence extraction, viewing, citations and fixed-source lookup. Keep course research policy distinct from per-reply tutor opt-in. |
| `notebook.py`; `recovery.py` | `learning/workspace.py`: saved learner work, notes, drafts and reading position. |
| `memory.py` generation cache and structured-call orchestration | `generation/engine.py`; give `MemoryProvider` a name that describes validated generation rather than general learner memory. |
| `generation_recovery.py`; job lifecycle portions of `jobs.py` | `generation/jobs.py`: durable retries and scheduling are one responsibility. |
| `providers.py`; `credentials.py` | `generation/providers.py`: keep real provider adapters and key storage together. Move structured-output validation/repair orchestration into the engine. |
| `usage.py` | `generation/usage.py`: retain accounting as a separate, coherent responsibility. |
| `models.py`; `quality_models.py` | Shared contracts in `schemas.py`; question-repair-only shapes can live with `assessment/questions.py`. Preserve persisted schema and stage identities. |
| `observability.py`; `runtime_lock.py`; `work_context.py`; repeated clock helpers | `runtime.py`: small runtime primitives without feature imports. |
| JSON/hash helpers currently in `database.py` and `memory.py` | Pure serialization/hash helpers in `database.py`. Migrations must not import generation or course workflows. |
| `tutor.py`; `visuals.py`; `archives.py`; `config.py`; `errors.py` | Retain their recognizable responsibilities in the locations above. Update imports and naming rather than redesigning them. |

Keep prompt text alongside its owning workflow. Shared citation instructions belong
with the evidence contract in `materials.py`. There is no need for a new prompt
file or class for every model call.

## Ownership and readable workflows

### Give assessment preparation one front door

`assessment/preparation.py` should explain Begin test from top to bottom:

1. Apply public access rules and recover an already active matching attempt.
2. Find an eligible, unissued preparation.
3. If ready, ask `attempts.py` to issue it transactionally.
4. Otherwise, queue/reuse a preparation task through the scheduler.

The route calls this operation; the job worker does not implement a second copy.
The synchronous compatibility endpoint can await the same preparation operation,
while the UI endpoint returns a task. Preserve each endpoint's existing response
contract.

Question generation, repair and publication should likewise read as named steps
within `questions.py`. Extract meaningful functions such as `load_pending_bank`,
`author_questions`, `audit_questions`, `replace_rejected_questions` and
`prepare_question_bank`. Return the verified bank and audit to its lesson or test
preparation caller for publication. Keep the question helpers in the same file.
Do not turn each step into another module.

Distinguish model-output repair, pending-question repair and durable task retry:
the engine, question workflow and scheduler respectively own those responsibilities.
Sharing a word such as "recovery" does not make them interchangeable.

### Keep the worker generic

`generation/jobs.py` owns queue records, priority, retry timing, pause checkpoints,
cancellation and task state. It should not decide whether a student may take a test,
select a course's next chapter, or choose assessment questions.

Register a small explicit mapping of task names to feature functions at application
construction. The worker calls those functions. This removes its large feature
dispatch branch without introducing a plugin framework or one handler file per job.

### Separate preparation from learner access

Use explicit entry points for private preparation and public opening/issuance.
Avoid relying on a trail of permissive `preload=True`/`for_preparation=True` flags
to explain why an access check is skipped. Public operations enforce access;
private preparation operates on an already validated, bounded work plan and never
marks future lessons introduced or mastered.

Generation should return content and audit evidence. The owning lesson/item
workflow publishes it. Grading remains deterministic in `attempts.py`, which asks
`progress.py` to record the applicable learning result. Progress calculations must
not import the attempt orchestrator back again.

### Make dependencies one-way

```mermaid
flowchart TD
  A[API handlers] --> B[Learning and assessment workflows]
  B --> C[Generation engine]
  C --> D[Provider transport and usage]
  B --> E[Database, policies, schemas, runtime and errors]
  C --> E
  D --> E
```

The application factory wires the scheduler's feature callbacks. The scheduler
does not import the API or application factory. Foundational modules do not import
feature workflows. Move local imports to normal imports once the underlying
cycles are removed; keep local imports only for a specific remaining technical
reason, rather than using them as the architecture.

### Give saved state a named owner

Keep the current SQLite representation during this refactor. Consolidate access
to each kind of saved state behind the owning module's straightforward read/save
functions, rather than a new generic repository framework.

| Saved state | Owner |
| --- | --- |
| `lesson-bank:*`, `fresh-bank:*`, rejected-question feedback | `assessment/questions.py` |
| `test-preparation:*`, `preload:*`, ready/issued inventory | `assessment/preparation.py` |
| Task rows and `job-recovery:*` | `generation/jobs.py` |
| Validated generation cache and response diagnostics | `generation/engine.py` |
| Attempts, answer snapshots and results | `assessment/attempts.py` |
| Progress, assessed gaps and review state | `learning/progress.py` |
| Drafts, `resume`, notes and reading positions | `learning/workspace.py` |
| `tutor-search:*` and association with a saved tutor turn | `learning/tutor.py`, using the material lookup functions |

Archive export/restore still coordinates the complete library. Each owner exposes
one clearly named cleanup operation used by course purge, so future state does
not require adding scattered key-prefix guesses to unrelated feature code.

Keep checked-item publication and its preparation-manifest update in the same
SQLite transaction. Likewise, consume a prepared form and create its issued
attempt atomically. Pass the connection to the relevant named save functions;
separating source files must not split these operations into independent commits.

## Four implementation stages

### 1. Establish the structure and HTTP boundaries

- Create the shallow destination layout and move the shared contracts, policy,
  runtime and database primitives first.
- Remove the dependency from database migration to generation memory, and imports
  of curriculum merely to obtain a timestamp or access helper.
- Extract HTTP handlers from `create_app`; redistribute all four old API modules
  by feature and consolidate request/provider selection.
- Preserve lazy credential resolution: opening a ready test must not construct a
  provider or require an API key.
- Remove the old route files and empty `src/routers` package when their callers
  have moved.

Review result: `app.py` is an application assembly file. Each endpoint has a
predictable home, and foundational helpers no longer pull in teaching workflows.
These are moves and boundary changes, not a rewrite of the assessment algorithm.

### 2. Consolidate assessments and preparation

- Move attempt issuance/grading out of the general learning module and exam
  orchestration out of `JobManager`.
- Put preparation inventory, unused-form lookup, start and preloading together.
- Separate model-free item/version operations from question generation.
- Replace the duplicated lesson/fresh-bank repair orchestration with one explicit
  question pipeline and named policies for their actual differences.
- Keep learner reports and held-out evaluations as clear, separate responsibilities.

Review result: a maintainer can follow Begin test through the API, preparation and
attempt code without reading the worker. They can follow rejected-question repair
inside the question workflow without jumping back into curriculum generation.

### 3. Simplify generation and task execution

- Make provider code handle real service transport/credentials; make the engine
  handle structured responses, caching and model-output repair.
- Consolidate durable retry scheduling into the worker and keep its state
  vocabulary in one place.
- Replace feature-specific dispatch with the explicit registered-function mapping.
- Preserve streaming, pause checkpoints and accounting boundaries. Remove fake
  request objects used to pass provider settings into internal calls.

Review result: changing retry timing has one home. Changing a provider's request
format has one home. Neither change requires editing assessment access logic.

### 4. Finish learning/material consolidation and remove the old tree

- Consolidate import/batched planning, lesson/remediation and progress/gaps under
  their respective owners; merge notes/drafts/position into the workspace module.
- Consolidate source/citation/reference operations into `materials.py`.
- Move tutor, visuals and archives with minimal internal changes.
- Replace misleading generic function names at touched boundaries with feature
  names, such as `prepare_lesson`, `prepare_test`, `begin_test` and `submit_attempt`.
  Use named keyword arguments for different operation modes.
- Update all imports, launcher/CLI references, existing tests and documentation;
  remove old modules and temporary forwarding imports.
- Add one short `backend/README.md` describing where to make common changes.

Review result: only the destination layout remains. The navigation guide points to
real owners and ordinary functions, rather than layers of compatibility wrappers.

## Preserve the working application

Keep the FastAPI entry point, HTTP paths/payloads, SQLite schema, archive format,
stored IDs, keyring scope and data-directory location stable. Moving code does not
justify a data migration. Preserve prompt bytes, hash serialization and persisted
generation stage/schema names while relocating them, so formatting alone does not
invalidate caches and trigger paid regeneration.

Preserve prerequisite gating, private future preparation, independent question
audits, exact-set grading, fresh unseen scored forms, ready-form reuse, neutral
practice, held-out evaluation separation, citations, usage allowances, cancellation
and restart recovery. Keep lesson introduction distinct from generation.

The existing API purpose `practice` means a scored ordinary check; `bank_practice`
is neutral practice. Make that distinction clear in internal names and comments
without silently changing persisted values or client contracts.

The working tree already contains substantial feature changes. Implement each
stage as a focused follow-up, preserving those changes and saved learning records.
Update existing tests/imports as needed and reuse the relevant existing tests for
confidence. No new test suite, checking framework, coverage target or additional
approval process is proposed.

## How to judge whether the refactor helped

- A developer can locate a feature from its name and follow its normal path in a
  few files with named steps.
- Test preparation and task scheduling have separate, unambiguous owners.
- Shared utilities no longer create dependencies back into curriculum or grading.
- The old historical route modules and overlapping recovery files are gone, and
  there are fewer substantive files overall.
- Exceptions to the structure are explained by a real responsibility, not by an
  arbitrary function-size or file-size rule.
- The application's existing behavior and saved records remain usable.

The implementation followed the four stages above. Future changes should retain
these ownership boundaries and consult the navigation guide before adding another
module or placing feature policy in the scheduler.
