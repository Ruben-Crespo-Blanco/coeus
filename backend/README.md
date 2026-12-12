# Backend navigation

Run the application from the repository root with
`python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`.
`app.py` constructs the application, registers task handlers and owns startup and
shutdown. HTTP handlers live in `api/`; teaching workflows do not receive HTTP
requests.

| Change | Start here |
| --- | --- |
| HTTP paths, responses or request boundaries | `api/courses.py`, `study.py`, `assessments.py`, `settings.py`, `library.py`; shared middleware in `api/http.py` |
| PDF import or course planning | `learning/courses.py`: `preview_import`, `create_from_import`, `create_course`, `plan_course` |
| Opening/preparing a lesson or remediation | `learning/lessons.py`: `open_lesson`, `prepare_lesson`, `with_remediation` |
| Begin test, saved ready forms or preparation ahead | `assessment/preparation.py`: `begin_test`, `prepare_test`, `schedule_preload`, `inventory` |
| Question authorship, blind checking or repair | `assessment/questions.py`: `prepare_lesson_bank`, `generate_question_bank`, `verify_question_bank` |
| Item versions or exact-set grading | `assessment/items.py`; `assessment/attempts.py`: `create_attempt`, `submit_exam` |
| Mastery, recall intervals, gaps or course navigation | `learning/progress.py` |
| Tutor conversation and external lookup | `learning/tutor.py` |
| Optional non-credit diagnostics and applied teaching focus | `learning/diagnostics.py` |
| Explanatory links between accessible concepts | `learning/connections.py`; `api/connections.py` |
| Explicit hints, help levels and reveal records | `learning/assistance.py`; `api/assistance.py` |
| Open practice, advisory feedback and private drawings | `learning/practice.py`, `practice_help.py`, `practice_media.py`; `api/practice.py` |
| Notes, notebook, drafts or reading positions | `learning/workspace.py` |
| Visual aids; reports; held-out evaluation | `learning/visuals.py`; `assessment/reviews.py`; `assessment/evaluation.py` |
| Structured responses, cache or diagnostics | `generation/engine.py`: `generate_structured`, `GenerationEngine` |
| Service requests, credentials or usage limits | `generation/providers.py`; `generation/usage.py` |
| Task model routes, admitted snapshots and context metadata | `generation/routing.py`, `generation/context.py`; `api/model_roles.py` |
| Queue execution, cancellation or retry timing | `generation/jobs.py`: `JobScheduler`; registered feature handlers in `app.py` |
| Evidence, citations, source PDFs or reference lookup | `materials.py` |
| Database/schema, access rules, runtime or archives | `database.py`, `schemas.py`, `policy.py`, `runtime.py`, `archives.py` |

## Follow a test

The start endpoint calls `preparation.begin_test`. It recovers a matching active
attempt, consumes an unused ready preparation, or queues/reuses preparation work.
Ready tests resolve no model credentials. A task returns preparation metadata;
questions and answer keys remain private until issuance.

Preparation asks `questions.generate_question_bank` for a checked bank, then saves
the item versions and preparation manifest in one transaction. `start_exam` uses
`attempts.create_attempt` and consumes the manifest in one transaction. Submission
grades the issued snapshot and asks `progress.record_assessment_progress` to update
mastery and recall. Historical `bank_practice` never changes mastery.

Lesson and fresh-form banks share `verify_question_bank`. Their audit schemas and
novelty requirements remain explicit at their respective call sites. Structured
output repair belongs to the engine; disputed-question repair belongs to questions;
durable task retry belongs to the scheduler.

## Ownership conventions

Feature code depends on the shared database, policy, schemas and runtime primitives;
those primitives do not import feature workflows. The scheduler calls registered
functions rather than importing teaching or assessment modules. `JobHandler`
declares the few per-task lifecycle differences alongside registration.

Public opening and issuance enforce learner access. Private lesson/chapter
preparation never marks a future lesson introduced or changes mastery. Prefetch
admission is bounded by the current/next chapter horizon in preparation.

Each owner exposes `delete_course_state(connection, course_id)` for its auxiliary
saved state. Archives coordinate these calls before deleting the course, in the
same transaction; normal linked rows use the existing SQLite cascades.

Provider factories accept a headers/settings mapping, both from HTTP and from
saved job configuration. Tests can inject synthetic providers through `create_app`.
No fabricated request objects are used for jobs.

Keep prompt bytes, stage/schema class names, hashing, SQL/archive formats, keyring
scope and data-directory defaults stable when refactoring. Run the existing checks
listed in the project README; no live provider call is needed for them.
