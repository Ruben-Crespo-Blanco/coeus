# Coeus prototype specification

## Product intent

Coeus is a closed-loop personal learning tool for independent learners, with a
longer-term goal of serving any subject and level. The immediate release proves
the learning workflow locally, before accounts, institutional features, and a
curated library. It prioritizes readable Python and a replaceable AI boundary.

The intended outcome is faster, better learning, measured through delayed recall,
transfer, and exam performance. The prototype implements mechanisms to investigate
that outcome; it makes no claim that the outcome has already been achieved.

## Agreed requirements

| Area | Requirement |
| --- | --- |
| Learner | One independent learner per local installation; no login |
| Material | PDF uploads; private local persistence |
| Organization | Course > chapter > unit > discretized concept |
| Instruction | Plan first, explanation second, Socratic dialogue after covered material |
| Progression | Fixed prerequisite order enforced by backend-graded tests |
| Tutor | Questions at any point in an opened lesson; adapts to reasoning and mistakes |
| Assessment | Multiple choices with potentially multiple correct answers; optional written reasoning |
| Mastery | At least one successful session, then repeated retrieval over time |
| Remediation | Target failed answers both in reopened lessons and in tutor dialogue |
| Freedom | Revisit any unlocked topic or repeat its test |
| Evidence | Cite uploaded or complementary evidence; surface conflicts and uncertainty |
| Providers | OpenAI, DeepSeek, Anthropic, and extensibility for local models/gateways |
| Interface | FastAPI backend first, with a template frontend |
| Deferred | Accounts, curated library, placement, calendar planning, permissions, billing |

## Explicit prototype defaults

These are implementation choices, not established educational constants:

- Two to five questions per lesson, roughly one per 250 words of generated teaching,
  and 80% exact-set accuracy to pass. Each concept is
  checked independently in cumulative tests.
- A linear prerequisite chain across the course's concepts. The AI proposes an
  order once, which is persisted and enforced by deterministic access checks.
  There is no editable prerequisite graph yet.
- The first concept is accessible immediately. Opening a lesson records that it
  was introduced; it cannot prove the learner actually read it.
- The learner initiates tests after reading/discussion. Tutor judgments cannot
  grant mastery or advance the concept sequence.
- Lesson checks sample 2–5 saved questions according to content length. Unit checks
  use up to two per lesson; chapter/course checks use one per lesson; recall uses
  up to two. Every included lesson is represented. Mistakes take selection priority;
  untested mistakes are retained. Previously issued tests remain immutable snapshots.
- Returning to missed items takes priority over due recall, then new learning in
  the suggested next activity. The learner can still navigate unlocked material.
- Passing once preserves access permanently. A later failure records a current
  gap and schedules a shorter review; it does not revoke previous unlocks.
- Even a passing test can contain missed items; those remain remediation targets
  until the next attempt replaces that concept's feedback.
- Recall is concept-based with intervals of 1, 3, 7, 14, 30, and 60 days. Retrieval
  in an ordinary or cumulative test can satisfy a due review. Early practice
  does not extend an interval. This is a simple expanding schedule, not FSRS.
- Supplemental research uses Wikipedia introductory extracts. It is not a general
  web research agent or a guarantee of authoritative cross-checking.

## Architecture

| Component | Responsibility |
| --- | --- |
| `backend/app.py` | Application factory, lifecycle, local-origin boundaries, HTTP routes, frontend serving |
| `backend/config.py` | Environment configuration and learning-policy defaults |
| `backend/src/models.py` | Validated API requests and AI-output schemas |
| `backend/src/database.py` | SQLite schema, transactions, connection lifecycle |
| `backend/src/providers.py` | Provider protocol, HTTP adapters, structured-output validation |
| `backend/src/sources.py` | PDF extraction, Wikipedia evidence, quote verification |
| `backend/src/curriculum.py` | Course planning, lesson creation, blind bank checking, remedial lessons |
| `backend/src/learning.py` | Access checks, immutable issued tests, grading, progress and recall |
| `backend/src/tutor.py` | Cited Socratic interaction using lesson and failed-answer context |
| `backend/src/memory.py` | Persistent validated generation stages and private diagnostic drafts |
| `backend/src/observability.py` | Structured rotating development logs and request correlation |
| `backend/src/credentials.py` | Per-provider OS keyring storage and nonsecret connection preferences |
| `backend/src/pedagogy.py` | Natural teaching voice, content-based question load, active-test study lock |
| `backend/static/` | Framework-free HTML/CSS/JavaScript template |
| `tests/` | Free, deterministic integration and provider-contract verification |

AI services receive evidence and return validated content. They do not have tools
that write progress, execute code, or unlock lessons. Conversation messages and
PDF extracts are treated as untrusted input. This reduces the consequences of
prompt injection, but cannot ensure the model always stays on topic.

An invalid output is given up to two repairs with specific schema/citation errors.
Server-issued excerpt IDs reduce transcription failures. Unresolved quote mismatches,
unsupported bank keys, ambiguous audit results, and provider failures stop generation
without publishing partial learning content. Teaching and question generation are
separate persisted stages. Valid teaching survives a failed audit; a rejected
question bank is regenerated. Transport failures are not automatically
retried because an already processed request may incur another charge. Concurrent
first opens can still cause duplicate generation costs; the first saved lesson
wins. Durable jobs, cancellation, and request deduplication are future work.

An independent bank-check call receives questions and options without the proposed
key. Its choices must agree with the author and carry verified citations. Both
calls currently use the same configured model, so correlated errors remain possible.

SQLite transactions serialize test submission. A request must contain exactly the
issued questions and unique valid choices. An attempt can be submitted only once.
The server saves the pass threshold at issuance so configuration changes cannot
silently change the grading rules of an in-progress attempt. Grading needs no AI
request and no provider credentials.

API keys can be supplied in request headers, saved by the local frontend in the
operating system keyring, or configured in provider-specific environment variables.
Saved keys are reused without sending them back to the browser. SQLite stores only
connection preferences; secrets are not part of persisted course data. Custom
endpoint keys are scoped by base URL. Keyring failures never fall back to plaintext.
Built-in vendor URLs
are fixed. A custom endpoint does not inherit a vendor API key; local HTTP is
allowed only on loopback and remote endpoints require HTTPS. The browser does not
call providers directly. There is no paid-access account or credit ledger.

The server is designed for loopback only. It restricts browser Host and Origin,
serves the template with a restrictive content-security policy, and adds no CORS
allowances. These boundaries do not replace authentication or protect against
other processes running as the same local user. SQLite stores private learning
text unencrypted, governed by the user's filesystem permissions. Course deletion
removes associated app records; it does not erase provider-side copies, backups,
or guarantee forensic deletion of database pages.

## API outline

All paths below are under `/api`; interactive schemas are available at `/docs`.

| Method and path | Behavior |
| --- | --- |
| `GET /health`, `GET /config` | Local status and nonsecret defaults |
| `GET/PUT /providers/{provider}/settings` | Read nonsecret connection status or save preferences and an optional OS-keyring credential |
| `DELETE /providers/{provider}/key` | Remove the selected provider/endpoint's saved credential |
| `GET /courses` | List saved courses |
| `POST /courses` | Multipart PDF and learner goal; generate a plan |
| `GET /courses/{id}` | Plan and access/progress flags |
| `DELETE /courses/{id}` | Delete the course and associated records |
| `GET /courses/{id}/next` | Suggested remediation, recall, or next lesson |
| `GET /courses/{id}/history` | Submitted scores, reasoning, and feedback |
| `GET /memory` | Counts of saved courses, chapters, units, lessons, questions, and stage statuses |
| `GET /courses/{id}/generations` | Generation stages and validation diagnostics without raw drafts |
| `GET /generations/{id}` | Generation diagnostics, including failed course planning |
| `GET /providers/models` | Account-visible provider model IDs, without generating tokens |
| `POST /concepts/{id}/lesson` | Open/create a lesson; include targeted remediation when needed |
| `GET /concepts/{id}/messages` | Saved tutor dialogue |
| `GET /concepts/{id}/conversation` | Dialogue with course/chapter/unit context and saved understanding state |
| `POST /concepts/{id}/messages` | Ask a question or answer the tutor |
| `POST /courses/{id}/exams` | Issue/resume a concept, unit, chapter, or course test |
| `POST /exams/{id}/submit` | Validate and grade one issued attempt |
| `GET /active-exam` | Resume the local learner's active test after refresh/restart |
| `POST /exams/{id}/leave` | Leave a test without grading or changing mastery |
| `GET /sources/{id}` | Inspect extracted source pages and external revision links |

Generation requests accept `X-AI-Provider`, `X-AI-Model`, `X-AI-Key`, and, for
`compatible`, `X-AI-Base-URL`. Environment configuration supplies defaults.
Provider protocol documentation: [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create),
[DeepSeek JSON output](https://api-docs.deepseek.com/guides/json_mode/), and
[Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create).
Provider model capabilities and context limits must be checked when configuring
a model; adapters cannot make a model support JSON or a larger context window.

## Validation and evaluation

Automated tests cover the complete PDF-to-plan-to-tutor-to-test flow, locked
content access, targeted remediation, source provenance, failed generation
rollback, exact-set grading, duplicate/foreign/incomplete answers, concurrent
submission, expanding recall intervals, cumulative gates, persistence, deletion,
provider request contracts, structured-output repair, secret-safe errors, and
browser Origin/Host restrictions. These tests use synthetic model replies, not
real knowledge or paid API calls.

Before describing Coeus as improving learning, run a small study with representative
learners and matched material. Compare time spent and performance against a baseline
study method. Use held-out questions and novel transfer problems at the end of
study, then delayed tests after 7 and 30 days. Record prior knowledge, attrition,
test-bank exposure, question ambiguity, and factual-error rates. The current
history records attempt times, answers, scores, and explanations; it does not yet
measure study duration or run a controlled learning study.

## Remaining product decisions

The [approved feature roadmap](features-for-review.md) records the user's decisions
for the next development stages. Feature approval does not mean implementation is
complete. Course editing (F13) is reserved for future course managers and is not a
student capability. OCR and figure interpretation (F16) remain deferred; multi-PDF
and folder-based course import (F16A) is approved separately. Reporting corrections
(F03) must preserve grading, coverage, prerequisites, and audit history under the
documented anti-gaming conditions.

Section 1 is accepted. Section 2 adds versioned assessment items, blind issue
review, checked alternatives, and an evidence dashboard, with rendered accessibility
validation pending. Reports never modify issued attempts, historical scores,
mastery, readiness, or prerequisite gates. A retired item without a checked
replacement blocks its required slot instead of reducing assessment coverage.
Archives include the item/report/revision records and accept Section 1 archives.
See [implementation checkpoints](implementation-sections.md) for acceptance steps.
Approved F19 visual course explanations is scheduled in Section 4 with technical
rendering and source/PDF retention dependencies; it does not reinstate deferred OCR.

No additional decision blocks the local prototype. Before broader distribution,
choose the repository license (including what “free personal use” permits), decide
how professional features relate to the public project, validate mastery policy
and test quality empirically, and design authenticated profiles, tenancy, provider
credential storage, cost controls, and migration policy. A conventional open-source
license and a personal-use-only restriction are different distribution choices;
no license has been inferred from the current product intentions.
