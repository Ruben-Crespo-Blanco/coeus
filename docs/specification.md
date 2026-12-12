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
- Lesson checks generate 2–5 fresh checked questions according to content length. Unit checks
  use up to two per lesson; chapter/course checks use one per lesson; recall uses
  up to two. Every included lesson is represented. Mistakes take selection priority;
  untested mistakes are retained. Previously issued tests remain immutable snapshots.
  Every new scored attempt uses newly authored, independently checked scenarios;
  previously issued questions are reserved for progress-neutral bank practice.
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

See [backend navigation](../backend/README.md) for workflow entry points and saved-state ownership.

| Component | Responsibility |
| --- | --- |
| `backend/app.py` | Application assembly, lifecycle and explicit task-handler registration |
| `backend/api/` | HTTP endpoints grouped by courses, study, assessments, settings and library; shared HTTP boundaries |
| `backend/config.py`; `database.py`; `schemas.py` | Configuration, SQLite schema/transactions and validated shared contracts |
| `backend/policy.py`; `runtime.py` | Prerequisite/study access, scope selection, logs, locks and cooperative generation hooks |
| `backend/learning/courses.py`; `lessons.py` | PDF import, batched planning, lesson creation and targeted remediation |
| `backend/learning/progress.py`; `workspace.py` | Mastery/recall, gaps, navigation, notes, notebook, drafts and reading positions |
| `backend/learning/tutor.py`; `visuals.py` | Saved tutoring/external lookup and cited visual aids |
| `backend/assessment/preparation.py` | Begin test, saved ready forms, preparation inventory and bounded preparation ahead |
| `backend/assessment/questions.py`; `items.py`; `attempts.py` | Shared authorship/audit/repair, model-free item versions, deterministic snapshots/grading |
| `backend/assessment/reviews.py`; `evaluation.py` | Verified learner reports and separate held-out evaluations |
| `backend/generation/engine.py`; `providers.py` | Structured-output repair and validated cache; service transport and OS keyring credentials |
| `backend/generation/jobs.py`; `usage.py` | Durable scheduling/retry/cancellation and per-call accounting/allowances |
| `backend/materials.py`; `archives.py` | Source evidence, PDFs, citations and reference lookup; learning archives and course lifecycle |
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
question bank is regenerated. The individual provider request does not retry transport
failures; durable jobs schedule bounded, accounted recovery attempts because an already processed request may incur another charge. Concurrent
first opens can still cause duplicate generation costs; the first saved lesson
wins on the legacy synchronous endpoints. The frontend uses persistent, deduplicated
jobs with cancellation, stage reuse, and explicit interrupted-job resumption.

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
call providers directly. There is no paid-access account or API-credit sales system.
Local usage records and user-configured estimate limits are separate from billing.

The server is designed for loopback only. It restricts browser Host and Origin,
serves the template with a restrictive content-security policy, and adds no CORS
allowances. These boundaries do not replace authentication or protect against
other processes running as the same local user. SQLite stores private learning
text unencrypted, governed by the user's filesystem permissions. Course deletion
moves learning data to Trash; permanent purge removes associated learning records
while retaining the separate usage ledger. It does not erase provider-side copies, backups,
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
| `POST /courses/{id}/exams` | Issue a prepared fresh test, generate inline for API clients, resume an active test, or start bank practice |
| `POST /jobs/exams/{course_id}` | Queue durable fresh test preparation; ready forms require explicit start |
| `GET /courses/{course_id}/question-bank` | List lessons and counts of eligible previously seen practice questions |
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

The [approved feature roadmap](round-01-core-learning/features-for-review.md) records the user's decisions
for the next development stages. Feature approval does not mean implementation is
complete. Course editing (F13) is reserved for future course managers and is not a
student capability. OCR and figure interpretation (F16) remain deferred; multi-PDF
and folder-based course import (F16A) is approved separately. Reporting corrections
(F03) must preserve grading, coverage, prerequisites, and audit history under the
documented anti-gaming conditions.

Section 1 is accepted. Section 2 adds versioned assessment items, blind issue
review, checked alternatives, and an evidence dashboard, with rendered accessibility
checklist subsequently validated by the user on 10 December 2026. Reports never modify issued attempts, historical scores,
mastery, readiness, or prerequisite gates. A retired item without a checked
replacement blocks its required slot instead of reducing assessment coverage.
Archives include the item/report/revision records and accept Section 1 archives.
Section 3 adds adaptive coaching modes, evidence-linked learning gaps, manual review
deferral, local per-call usage limits, and optional original-PDF evidence viewing.
Annotations and deferrals cannot affect graded requirements. Only new assessed
success resolves an observed error; model hypotheses remain advisory. Usage records
include retries/repairs and keep historical currency units. Unknown usage blocks
subsequent capped calls. Limits and accounting are excluded from learning archives
and retained on restore; prices are configured estimates rather than vendor bills.
Source policy is fixed at import and forms part of the import identity. Uploaded-only
courses do not request supplementary research. Optional PDF assets, gaps/evidence,
teaching modes, and review deferrals are included in schema-version-4 archives,
with older learning archives still accepted.
See [implementation checkpoints](round-01-core-learning/implementation-sections.md) for acceptance steps.
Section 4 implements the approved reference tools, multi-PDF import, local launcher,
optional evaluation, and visual explanations described below. It does not reinstate
deferred OCR.

No additional decision blocks the local prototype. Before broader distribution,
choose the repository license (including what “free personal use” permits), decide
how professional features relate to the public project, validate mastery policy
and test quality empirically, and design authenticated profiles, tenancy, provider
credential storage, cost controls, and migration policy. A conventional open-source
license and a personal-use-only restriction are different distribution choices;
no license has been inferred from the current product intentions.


## Section 4: private references, visuals, and evaluation

New modules: `imports.py` owns bounded preview/manifests and original-source mapping;
`notebook.py` owns unlocked contextual search and personal reference records;
`visuals.py` validates/audits cached illustration specs; `evaluation.py` owns opt-in
held-out forms and bounded timing. `library_api.py` exposes these through FastAPI.
`render.js` builds safe technical DOM/MathML; `library.js` supplies notebook/import,
visual, and evaluation UI using application-owned SVG and arithmetic rendering.
The root `launcher.py` checks readiness, reuses local instances, and launches a
single-worker loopback server. `runtime_lock.py` acquires an OS-held exclusive
profile lock before migration/job recovery, including manual Uvicorn startup.

| Endpoint under `/api` | Purpose |
| --- | --- |
| `POST /imports/preview` | Validate selected PDF uploads and return a manifest without paid generation |
| `POST /imports/{id}/start` | Queue generation from the validated private preview |
| `GET /search` | Search unlocked teaching, cited evidence, discussions, and notes |
| `GET /notebook`, `POST /concepts/{id}/notebook` | Read references or add a personal note/bookmark |
| `PUT/DELETE /notebook/{id}`, `GET /notebook/export` | Edit note body, remove entry, explicitly download cited Markdown |
| `GET /concepts/{id}/visuals`, `POST /jobs/visuals/{id}` | Read saved illustration specs or queue checked generation |
| `GET /concepts/{id}/evaluations`, `POST /jobs/evaluations/{id}` | Read public protocol status or generate checked held-out forms |
| `POST /evaluations/{id}/{phase}/start` | Issue one eligible single-use evaluation form |
| `GET/PUT /study-time/settings` | Read or change local timing consent |
| `POST /concepts/{id}/study-time` | Record bounded, sequenced time metadata when opted in |
| `GET /evaluation/export` | Explicitly download deidentified aggregate observations |

Import accepts 1-20 PDFs, 20 MB per file and 40 MB combined, without a total character/page ceiling. Planning and lesson evidence are bounded
by cached text batches and original-page spans, rather than truncating the course. The ordered version-1 manifest includes
relative names, checksums and page ranges. One-file imports preserve legacy cache
identity. Multi-document plan generation uses virtual combined page indices;
persisted concept references and citations resolve to original source IDs/pages.
Document ordinals distinguish identical names. The plan must cover every selected
document. Filenames are metadata: traversal/absolute paths are rejected, and no
server directory path is read. Exact duplicates and invalid extraction prevent
start. Text extraction does not establish figure coverage or interpret images.

Search excludes locked/trashed material and assessment banks. Notes and immutable
bookmark/citation snapshots are personal records, never model teaching evidence or
a grading input. Reads, writes, search, exports and generation follow prerequisite
and global active-test restrictions. Only opted-in bounded timing metadata remains
permitted during a test. Native PDF embeds are unloaded during tests.

Visual schemas allow bounded diagrams, line-chart data, arithmetic interactives,
and retained original source pages. Source citations, text alternatives and an
independent support/numerical/level audit are required before publication.
Arithmetic is parsed into a restricted AST, interval-checked to exclude poles and
unbounded ranges, and sampled before storage. The browser interprets this small
arithmetic data structure, never model code. Numeric tables accompany charts.
Retained PDF pages keep original context. Local PDFium/Pillow rendering provides
PNG page snapshots bounded to 1600 by 2200 pixels, embedded at a checked lesson
section_index. Original PDF browsing uses a third independent reference pane.
Snapshot and PDF responses use no-store; study embeds unload during tests and
all source/image endpoints retain study access gates. There is no external raster
image service, automatic figure cropping, OCR, vision interpretation or arbitrary HTML.
MathML is a bounded subset with literal fallback and text alternatives, not full TeX.
Native PDF, reflow and assistive-technology checks were manual and included in
the user's all-section acceptance on 10 December 2026; configuration details were
not supplied.

Each lesson can opt into one immutable-delay evaluation protocol. Generation
produces distinct immediate/delayed/transfer forms (two questions each), checks
near-duplicates against ordinary items, and independently audits each form's keys
and objective/skill/difficulty match. Ordinary reserve generation also excludes
held-out prompts. Public protocol responses omit banks/keys. Each issued form is
single-use; delayed availability uses actual immediate submission time plus 1-60
days, and transfer requires completed delayed submission. Leaving a form does not
supply a score. Deterministic grading saves observations without updating mastery,
prerequisites, remediation, assessed gaps, or ordinary spaced-recall intervals.
No claim of psychometric calibration, causal benefit, or learning efficiency is made.

Timing starts disabled, is local and explicitly enabled in settings, and counts
only bounded server-elapsed intervals from sequenced heartbeats. The browser skips
hidden, unfocused, settings, and detected-idle views. First/replayed heartbeats do
not add time. The 15-second cadence and 60-second inactivity rule give an estimate
of active-view time, not attention or total study time. Explicit report export
uses anonymous topic labels, aggregate phase scores/observed/left status, delay,
and optional active seconds; source content, titles, IDs and conversations are
excluded. Missing observations remain null. No background telemetry is sent.

Schema/archive version 5 adds notebook/citation snapshots, visuals/audits, held-out
protocols/attempt links, and recorded study sessions. Earlier version-2/3/4 archives
remain supported. Local timing consent is excluded and preserved on replacement;
usage/accounting remains local as before. Import previews are excluded and cleared
on restore; previews older than a day are cleaned on the next preview. Resumable
jobs retain their required raw upload payload separately until successful completion.
The version-4 upgrade saves `before-section-4-*.sqlite3` before migration. Launcher
checks do not unlock keyrings, test providers, install dependencies, update code,
or publish anything. See README for manual update and separate-profile rollback.


### Large course planning and reading workspace follow-up

Large inputs no longer face total text/page or 48-concept caps. `planning.py`
partitions complete source text into at most 24,000 characters and 12 page fragments
per request, keeping document boundaries and original page offsets. Each local
plan must reference every nonempty page in its batch. Dense pages split across
batches retain start/end spans; `concept_sources` supplies only the assigned spans
for downstream teaching, questions and visuals. Original evidence/page viewing
continues to use the original full source.

A bounded summary tree (at most eight groups per call) orders all leaf plans into
one course. Each ordering must include every supplied group exactly once; no leaf
is discarded or duplicated. Local sequences and the existing deterministic
prerequisite gates remain intact. Summaries communicate prerequisite needs and
skills taught; semantic completeness and ideal cross-batch pedagogy still depend
on model quality and require manual review. There is no empirical difficulty or
curriculum-quality guarantee. Cached leaf and summary stages resume after failure
or cancellation. The final course is committed transactionally after all stages
validate. Existing course identity/reuse is preserved. Upload byte/file-count,
local resources, provider capability, and configured usage safeguards still apply.

`reference.js` owns source document/page navigation independently of course reading
and chat. Citation links open that pane; retained originals display immediately,
while matching-file attachment supports older sources. Visual specs carry a
validated zero-based section_index and render inline in that passage. Older specs
fall back to matching citations. Source snapshots are rendered locally, without
provider/image-generation cost, and carry alternatives/captions. `pypdfium2` and
`Pillow` are runtime dependencies; native PDF operations are serialized. Generation
panels never expand themselves when work starts; new task details default to
collapsed and the sidebar reports active/attention counts. Folder selection leaves
non-PDF files visible but unchecked. No new schema migration is required.


### Course-wide notebook and adaptive workspace (10 December 2026)

Schema/archive version 6 adds `course_notebooks(course_id, body, revision,
updated_at)`, cascading with course deletion. `GET/PUT /api/courses/{id}/notebook`
reads or optimistically updates a learner-authored document (up to 100,000
characters). A stale revision yields 409 without writing. Reads/writes require
an active course and study access, but personal writing can begin before any
lesson is generated. It is never teaching evidence, model context or a grading
input. `GET /api/notebook?course_id=...` collects accessible anchored entries;
course-scoped search and Markdown export include the shared document. Archives
include these documents; older version 2-5 archives receive an empty table on
import. Version-5 migration saves `before-course-notebook-*.sqlite3` first.

`course-notebook.js` owns the shared editor, 600-ms debounced serialized autosave,
explicit save, device-local draft recovery and stale-write handling. Course changes
load the correct document; lesson changes within the same course retain the editor.
Successful saving clears the recovery copy. Unsaved note text remains private
browser storage when available; the SQLite document is the authoritative saved
copy. Navigation, test start and notebook export flush pending changes. During
an active test, notebook APIs and its pane obey the same restrictions as study.

Workspace controls independently open/close material, teacher, reference and
notebook. Closed panes are hidden and excluded from the grid, with reopening in
the toolbar. Openness persists with appearance-independent panel preferences.
Workspace container width and the open-pane count govern one/two/three/four columns;
three panes use a full-width final row at the two-column breakpoint. The existing
reading/dialogue balance applies when material and teacher are the only open panes.
No automatic teaching generation or provider call accompanies notebook use.


### Manual implementation acceptance (10 December 2026)

The user validated all implementation-section checklists and follow-ups, including
the course notebook and adaptive workspace. The [acceptance record](round-01-core-learning/implementation-sections.md)
marks these as user-validated. Historical automated/browser limitations remain
documented; no additional agent-run tests or formal conformance/efficacy claims
are implied. Deferred manager editing and OCR/figure interpretation remain deferred.


### Round 02 Group 1: layout and navigation

UI01-UI04 add frontend-only modules `layout.js` and `navigation.js`. The former
stores per-course validated pane order, open flags, relative widths and one personal
preset in `coeus.layout.{course_id}`. Responsive flex rows have a 300 CSS-pixel
multi-pane minimum; single-pane narrow rows use available width. Dividers provide
pointer and keyboard control. Actual DOM order follows pane order, with a
state-preserving browser move operation when available. Focus view is temporary,
leaves underlying state intact and exits before exam visibility is captured.

The latter uses existing course/progress responses for title filtering, breadcrumbs,
sequential previous/next actions, persistent outline expansion/sidebar position,
and library sorting/pins. `coeus.library` stores sort, pins and device-local recency;
`coeus.navigation.{course_id}` stores expansion/scroll state. None contains keys or
lesson text. No backend schema, archive, provider or scoring changes are made.
Current-course visibility is preserved even when its title misses a library filter.
Locked topics remain non-actionable and test mode hides/inerts all new study controls.

See the [new manual checkpoint](round-02-ui-qol/implementation-groups.md). Round 01's
acceptance does not validate these changes. Groups 2-3 remain unimplemented; UI05 is
deferred and UI08 rejected.


### Fresh scored tests and historical practice (11 December 2026)

Every new mastery, cumulative or due-recall attempt uses newly authored scenario
versions, preserving fixed slots, objectives, skill/difficulty targets and multi-select
requirements. The author sees previous course prompts; Unicode-aware lexical checks
reject repeats and renumbering. A blind FreshTestAudit independently solves keys,
checks ambiguity/coverage/difficulty and explicitly confirms a novel reasoning scenario.
Held-out evaluation prompts remain excluded and are never disclosed to the author.
There is no fallback to previously seen or reserve items after generation failure.

The UI queues durable `exam` jobs. Private `test-preparation:` app-state records retain
checked items per concept across retries, bind a ready preparation to one scope and
purpose, and are consumed transactionally on issuance. Public job results contain only
metadata. Previously exposed IDs are checked again during issuance. Starting is an
explicit learner action; completion alone never activates test isolation. Existing
active attempts remain recoverable without generating new questions. Duplicate active
preparation requests for a scope share one background job. Course deletion purges the
private preparation state; backup/restore retains it with the other local records.

The question bank derives only from issued ordinary/recall snapshots, including left
attempts and pre-change history. Unissued drafts, retired items and evaluation forms
are excluded. `bank_practice` attempts reuse those questions without model access,
use the normal isolated test workspace and exact-set feedback, and bypass all mastery,
recall, remediation and assessed-gap mutations. They also stay out of dashboard/review
recency evidence. Historical `purpose=practice` remains the mastery-check API value.
Held-out opt-in evaluation protocols retain their separate one-use forms.

Manual validation: [fresh tests and practice bank](assessment/fresh-tests.md).


Fresh-test recovery (11 December 2026): per-question audit diagnostics distinguish
novelty, ambiguity, key and coverage failures. One automatic replacement round per
run keeps valid questions server-side unchanged and blindly rechecks the full bank.
Persistent failures retain a context-bound `fresh-bank:{preparation}:{concept}` draft
for targeted resumption, separate from lesson recovery and other retakes. New
reasoning situations are required; changing names or a presentation setting is not
novelty, while the same objective and accurate historical facts are allowed. Fresh
audit cache rejection is scoped to its pending proposal, including resume paths.
Private draft state clears after publication or course purge and survives Trash.


### Durable automatic generation recovery (11 December 2026)

Production Settings enable automatic recovery. Durable jobs classify recoverable
content/format/schema failures and temporary transport/provider failures as `retrying`;
access, balance, usage, missing-input and context-capacity blockers as `blocked`.
Retries use persisted `job-recovery:{id}` app state and due-time worker selection,
not a sleeping worker. The default six unsuccessful cycles per 24-hour task window
limit repeated automatic calls; exhausted windows defer automatically rather than
failing. Explicit Try now remains available. All calls retain existing usage accounting
and configured caps, including unknown-usage blocking. No provider/model fallback
is implicit. Direct synchronous API clients retain their error contract; learner UI
requests use durable jobs.

Fresh-question repair checkpoints one slot at a time, carrying only failed-check
names and rejected prompts back to the author. Whole-bank blind verification still
controls publication. Exact referenced legacy audit diagnostics can populate old
pending drafts without adopting another preparation's bank. Earlier accepted banks,
immutable attempts, gates and practice isolation are retained.

Jobs interrupted at shutdown resume automatically. Persisted wait timing survives
restart and archive restore. Explicit cancellation is preserved. Only the latest
pre-upgrade failed test request is automatically adopted at startup. Other historical
failed requests remain historical. Blocked/manual continuation can update connection
configuration without retaining keys in job payloads. Raw model failures stay in
private diagnostics, available through GET /api/jobs/{id}/diagnostics under study
access restrictions; public job state exposes progress, retry timing and meaningful
access actions. UI version tracking ignores stale failure snapshots after recovery.


### Prepared study flow (12 December 2026)

GET /api/courses/{id}/assessments exposes metadata-only preparation/attempt and
lesson-generation inventory independently of the recent job list. A ready unused
form is reused until issuance; its record remains discoverable without its task.
POST /api/courses/{id}/tests/start returns an active/new attempt or a shared durable
preparation job. The frontend persists explicit Begin intent and automatically
issues a ready form only on the matching course/lesson. It never opens a background
preparation without intent. Ready and active tests require no provider lookup.
The lesson title and Begin action are outside the resizable/collapsible panes.

POST /api/concepts/{id}/preload validates an unlocked introduced anchor and privately
prepares its test, current chapter material/review and the next chapter material.
The trusted lesson_prefetch path writes lesson content without setting introduced
or mastered and does not return teaching. Its scope is bounded to those chapters;
public study/issuance gates are unchanged. Chapter-review generation may precede
mastery/introduction, but issuance may not. Requested jobs, current tests/current
chapter and next-chapter work have descending priority. Cancelled automatic scopes
are not recreated by completion callbacks.

The job-context pause hook suspends generation between requests/stages during an
active exam. In-flight requests can complete usage accounting and then wait before
publishing, avoiding cancellation/rebilling merely to start a cached test. Active
study and inventory APIs remain locked; queued work resumes after the exam. Cached
lesson GET records introduction only after public access validation. Preload anchor
state is backed up with other app state and removed on course purge.

Current behavior and manual checks: [smooth study flow](assessment/smooth-study-flow.md).
