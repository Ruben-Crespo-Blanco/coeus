# coeus


Coeus is a Learning Management System with a workflow based on the best learning science knowledge available. It has a fastAPI-based backend and will guide the student through the content in an orchestrated method to maximize learning depth and speed. Learning is tested regularly to induce the use of active recall and active learning based on the mistakes on the tests. Spaced repetition is automatically handleded upon login, and the student is handheld the whole way through learning.

A student can upload a file of content of their choosing, or have access to a pre-curated content library based on standard educational content based on their chosen level, or on the level the platform find they are at by evaluation. The content will be read by an agent that will divide it into discrete units, generate custom lessons following the socratic method, and generate standardised multiple choice exams to objectively evaluate the progress of the student. The dominion of the matter is determined by the evaluation, and the contents and topics of the questions of the each exam is based on spaced repetition, active learning and active recall.

Still in construction.

Approved roadmap and deferred items: [feature decisions and implementation sequence](docs/round-01-core-learning/features-for-review.md).
Implementation checkpoints: [all sections and follow-ups manually validated by the user on 10 December 2026](docs/round-01-core-learning/implementation-sections.md).
Changes: [changelog](CHANGELOG.md).
Backend maintenance: [workflow and module navigation](backend/README.md).
Feature review rounds: [documentation index](docs/README.md).
Reviewed UI scope and decisions: [Round 02 - UI and quality of life](docs/round-02-ui-qol/features-for-review.md).
Current UI checkpoint: [Round 02 Group 1 manual validation](docs/round-02-ui-qol/implementation-groups.md#group-1-manual-validation).

## Local prototype

The first prototype is a **single-learner, backend-first application** with a small
HTML/CSS/JavaScript frontend. No account is required.

1. Upload a text-based PDF and describe your goal and starting level.
2. Receive a course plan organized into chapters, units, and small concepts.
3. Open the first concept, read a cited lesson, and discuss it with a Socratic tutor.
4. Pass an objectively scored multi-select test to unlock the next concept.
5. Revisit unlocked content, work through mistakes, and return for spaced recall.

### Run

Requires Python 3.12 or newer. From the repository root, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Open [the local app](http://127.0.0.1:8000) or [the API documentation](http://127.0.0.1:8000/docs).
If Python is managed by `uv`, `uv venv --python 3.12` and
`uv pip install --python .venv/Scripts/python.exe -r requirements.txt` are equivalent.
On macOS/Linux, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

### Local launcher and updates

After the one-time environment/dependency setup above, double-click
**Launch Coeus.cmd** on Windows, or run:

```powershell
.venv\Scripts\python.exe launcher.py
.venv\Scripts\python.exe launcher.py --check
```

The launcher checks Python/dependencies, writable storage, SQLite integrity, and
OS credential-backend availability. `--check` does not start the server or open a
browser. Keyring detection does not read secrets or prove the store is unlocked;
use the app's connection check for the selected provider. `--no-browser` starts
without opening a tab. On macOS/Linux, use `.venv/bin/python launcher.py`.
It binds only to `127.0.0.1`, reopens a matching running profile in ports 8000-8020,
or chooses a free port in that range. `--port` changes the starting port and
`--data-dir` selects a separate profile. Keep the console open; Ctrl+C stops it.
Only one process per profile is allowed, including manually launched Uvicorn.
There is no automatic installation, update, public hosting, or account creation.

Before updating, export a learning archive, stop the old server, and retain your
current code revision and `.env` configuration. Apply the update and install its
requirements manually, then run `launcher.py --check` and launch normally.
Schema upgrades create consistent pre-migration SQLite snapshots under
`data/backups/`; Section 4 uses `before-section-4-*.sqlite3`. Learning archives
exclude local usage accounting, connection preferences, and credentials; the raw
SQLite snapshot retains local database state. Keep backups private.

To roll back, stop the server, keep the current profile intact, and use a separate
checkout/environment of the previous revision. Copy its compatible pre-upgrade
SQLite snapshot into a **new data directory** as `coeus.sqlite3`, then run that
revision with `COEUS_DATA_DIR` pointing there. Do not open the upgraded database
with older code or overwrite it during rollback. The OS keyring remains local;
archives/snapshots do not contain API keys. Updates and rollback never run
implicitly through the launcher.

Enter a provider, its model ID, and an API key in the frontend, or configure them in
`.env`. DeepSeek defaults to `deepseek-flash`, with `deepseek-v4-pro` also suggested
in the Model field. Enter the exact API model ID, not just `Deepseek`. Other
providers require an explicit model ID. Choose a model supported by your account
that handles JSON output and the document's context size.

The model dropdown supports every suggested model plus a **Custom model ID**
entry. **Load available models** reads the provider's account-visible `/models`
list using your credentials without generating a lesson. Selecting a model does
not fall back silently to a different one.

Supported integrations are OpenAI, DeepSeek, Anthropic, and OpenAI-compatible
endpoints, including local model servers and commercial gateways. A compatible
endpoint must support `/chat/completions` and JSON-object output. For example,
a local server may use `http://localhost:11434/v1` as its base URL.

Provider keys entered in the frontend are saved automatically in the operating
system's credential store using `keyring` (Windows Credential Manager on Windows).
The local backend reuses the saved key after refreshes and restarts. Keys are never
returned to the browser or written to SQLite, logs, or browser storage. The UI shows
saved-key status, supports replacement, and has **Save connection** and **Remove
saved key** controls. Provider model/endpoint preferences are saved in SQLite.
Compatible endpoint keys are scoped to their exact base URL, preventing a new
endpoint from inheriting another endpoint's key. If the OS keyring cannot save a
key, the app reports the failure and does not fall back to plaintext. Linux
installations need an available/unlocked system keyring service.
The selected provider receives source extracts and
conversation context. Optional Wikipedia research sends concept titles/objectives
to Wikipedia; disable it globally with `COEUS_EXTERNAL_RESEARCH=false`, or select
**Uploaded sources only** when creating a course. Source policy forms part of
course identity; changing it creates a separate course rather than silently
reinterpreting saved lessons.

Bind to loopback only. This prototype has no authentication or tenant isolation.
Courses, extracted source text, conversations, and test history are stored in
`data/coeus.sqlite3`, excluded from Git. Background jobs retain uploaded PDF bytes
until success so failed or interrupted work can resume; successful jobs discard
their raw upload. **Keep the original PDF privately** opts into a separate saved
copy for page viewing and backups; it is off by default. Older sources can have
their matching PDF attached from a citation's evidence viewer. Citations always
retain the extracted page text even without a PDF copy. The legacy `backend/coeus.db` is untouched
and is not used by the prototype.

### Saved content and development diagnostics

The frontend queues course plans, lessons, fresh tests, and teacher replies as durable local
jobs. **Generation tasks** stays minimized by default; its sidebar button shows active
work and tasks needing attention. Open it for stages, cancellation, resumption,
and finished course links. Individual task details also start collapsed. Refreshing does not cancel generation.
Unfinished jobs continue automatically after restart; validated stages are reused.
Recoverable model-quality and temporary service problems trigger saved automatic
retries. Technical details live under Development diagnostics. Access, credit and
usage-limit problems show an actionable waiting state; Continue saved preparation
uses your current connection settings. Cancel remains final.

Automatic recovery uses provider access and can incur additional charges. By default,
six unsuccessful preparation cycles per task are allowed per 24-hour recovery window,
then the saved task waits for its next automatic window. Retry timing is shown; Try now
requests an earlier attempt. A cycle can make several model calls. Existing configured
token/spending limits apply to every call; retrying never bypasses them.
Import shows model-connection readiness beside the form. **Configure model** opens
settings and returns to the intact selection/goal. When a course finishes, **Start
learning** opens its next lesson directly; task details can stay minimized.

Only one generation job runs at a time. Use one server process/Uvicorn worker.
Fresh tests and independent issue reviews use the same job controls.
Cancellation stops local processing but cannot guarantee the provider stops billing.
Tutor replies stream as provisional text and enter the transcript only after
schema and citation validation. Compatible servers may return a complete response.

Chat drafts, test choices/reasoning, and per-lesson reading position autosave to
SQLite. **Resume …** returns to the last lesson; an active test restores its own
draft while retaining study restrictions. Draft saving never submits a test.

**Backups & Trash** exports a versioned learning archive and previews imports
before replacing the library. Restore validates in a separate database, creates
a safety archive in `data/backups/`, then replaces learning data transactionally.
Sources, lessons, transcripts, attempts, progress, drafts, jobs, question versions,
issue reports, correction history, learning gaps/evidence, review deferrals,
teaching modes, source policy, opted-in PDF copies, notebook/citation snapshots,
visual specifications/checks, evaluation protocols/attempts, and recorded active
time are included;
API keys, connection preferences, and browser appearance preferences are excluded.
Timing consent is excluded and the current local opt-in remains unchanged on
restore. Import previews are excluded; resumable jobs keep their own input payload.
Current saved credentials remain configured after restore. Usage records and
spending limits stay on this machine and are not replaced by a learning archive,
so restoring an older course library cannot reset spending counters. The archive limit is
100 MB. Treat archives and automatic backups as private learning records.
Deleting a course moves it to Trash; restore preserves its history. Permanent
deletion requires a separate confirmation and does not erase existing backups.
The first Section 1 schema upgrade saves a consistent SQLite snapshot before
migration. See the [manual checklist](docs/round-01-core-learning/implementation-sections.md#section-1-manual-validation).

Course overview pages use `/courses/{course_id}` and individual lessons use
`/courses/{course_id}/lessons/{concept_id}`. These are FastAPI routes with actual
links, so refresh, bookmarks, opening a new tab, and browser back/forward work.
Lesson URLs enforce prerequisite access on the server. Cached pages do not need
another AI generation. The lesson page links back to its course and shows its
chapter/unit context.

The open course's chapter/unit/lesson outline sits directly below it in the left
sidebar. Each level is collapsible and the current lesson is highlighted, leaving
the main pane for reading and discussion. Submitted test feedback distinguishes
correct selections, wrong selections, and missed correct answers with both color
and explicit labels. Generation tasks have individual minimize/dismiss controls,
a finished-task dismissal action, and a restore-dismissed action. Dismissing a
running task only hides it; cancellation remains a separate action.

Tutor discussions are saved per concept and linked through that concept to the
course, chapter, and unit. Reopening its lesson restores the transcript and the
tutor's understanding state. Learner messages are committed before a provider
request; a failed reply leaves a saved message with a retry action. Message IDs
make reply retries idempotent. All messages are retained, while recent turns and
a saved compact understanding summary provide model context.

The tutor moves from explanation to application and reasoning, crediting what
the learner demonstrates. Once all three are demonstrated and no substantive gaps
remain, it stops routine questioning and recommends the test. The lesson displays
a **Take the test** action. This readiness assessment is advisory: only objective
test results grant mastery or unlock content. Failed test items reset tutor
readiness for targeted discussion. The student can still ask follow-up questions
or take an available test without waiting for a recommendation.

Courses, their chapter/unit structure, lessons, question banks, and answer audits
are persisted. Re-uploading the same extracted PDF text with the same learning
goal reopens its saved course. Teaching, question generation, and independent
answer checking are separate cached stages: a failed later stage does not discard
earlier valid teaching. Rejected question banks are regenerated while teaching is
reused. Existing databases migrate automatically without removing saved progress.

The footer shows saved-content counts. Open **Generation history** within a course
to inspect stage status, provider/model, generation references, and failed fields.
Failed drafts and validation reports are kept privately in SQLite, separately from
published lessons; they cannot unlock content. API diagnostics expose metadata,
not raw drafts or test answer keys. A generation reference can also be inspected
at `/api/generations/{reference}`, including a failed course-plan generation.

Development events are written as rotating JSON lines to `data/logs/coeus.jsonl`
(5 MB per file, three backups). They include request IDs, timings, provider status,
generation stages, cache hits, and validation-failure categories. Responses include
`X-Request-ID`, and errors show a request reference. Routine logs exclude API keys,
PDF text, prompts, and model answers; private generation drafts remain in SQLite.
Configure log verbosity with `COEUS_LOG_LEVEL`. Inspect recent events with:

```powershell
Get-Content data/logs/coeus.jsonl -Tail 30
```

Citation generation prefers server-issued excerpt IDs, resolved to exact source
pages and quotes. Direct quotes are checked with whitespace/Unicode normalization;
invented citations remain rejected. Schema and citation errors receive up to two
repairs with specific failed-field feedback per request. Durable generation jobs
schedule further recovery for rejected content or temporary transport failures,
retaining validated stages and accounting for potentially billed retries. Known DeepSeek models use non-thinking
mode and an explicit output budget for these structured generation tasks.

### Learning rules

**Teaching style** offers adaptive coaching, a concise explanation, a worked example,
or a harder application within the current lesson. Coaching uses recent objective
checks, saved reasoning, and demonstrated understanding. It cannot change test
length, pass thresholds, the course sequence, or unlock decisions. A failed reply's
retry retains its originally selected style.

Expand **Learning gaps & teaching hypotheses** in a lesson to inspect the question,
reasoning, dates, and related-topic evidence behind a teaching note. You can annotate
or dispute it without deleting assessed mistakes. A new successful assessment of
the corresponding objective can resolve an assessed gap; discussion-only hypotheses
remain provisional without that evidence.

**Review queue** offers a small batch, prioritizing mistakes and then due recall,
with reasons, interval rules, and last-check evidence. Deferral is manual until
you return the topic; it changes recommendations without changing grades, due
dates, intervals, or prerequisite gates. An unpassed prerequisite still needs its
ordinary check before later lessons can open. There are no calendar reminders.

### Usage and evidence controls

In Settings, **Load usage & limits** reads the selected provider/model/endpoint's
accounting period and recent requests. Configure optional token and estimated
spending limits, input/output prices **per million tokens**, a currency, and a
price source/date note. No current vendor prices are supplied or fetched. Estimates
use configured prices at request time, without automatic cache discounts or other
billing adjustments; missing usage or prices remain unknown. Currency changes after
recorded requests require an explicit new period; historical records keep their units.

**Check connection** makes a small billable JSON capability request, bounded to
128 output tokens per attempt with the existing bounded schema repairs. Frontend
imports run this check before queuing document generation. It checks the selected
connection and JSON output, not factual teaching quality or document context capacity.
Every HTTP generation call, including repairs, checks the local limits first.
Cache hits need no call. A completed call can exceed a limit; subsequent calls then
stop. Unknown or still-in-flight usage blocks further capped calls until settings
are reviewed or a new accounting period is explicitly started. Reset preserves
history and never changes the provider's bill. This is not a guaranteed billing cap.

Citation links show source type, a highlighted verified quotation, and surrounding
page text. Retained PDFs can be viewed at the cited page, with a separate native
viewer link where embedding is unsupported. **Compare cited evidence** on an issue
with multiple sources opens side-by-side context and preserves the stated uncertainty.
Exact matching establishes provenance, not factual truth. Embedded PDF viewers unload
when a test begins; the application cannot revoke files or outside tabs already owned
by the learner. OCR and automatic figure interpretation remain deferred.

See the [Section 3 manual checklist](docs/round-01-core-learning/implementation-sections.md#section-3-manual-validation).

### Assessment and progression

**Your next step** explains the recommended activity. Expand **Learning evidence
and prerequisites** to distinguish Unlocked, In progress, Passed, Needs review,
and evidence still limited. Locked lessons name their unpassed prerequisites.
A due topic keeps its previously earned access. The dashboard discloses the pass
threshold, exact-set scoring, and per-concept requirement before testing.

Lesson passages, saved teacher replies, and issued questions have **Report an
issue** controls. A report creates a separate case; duplicates on the same
version reuse it. Report descriptions are retained as untrusted annotations and
never supplied to the blind verifiers. Outside tests, the frontend queues review;
during a test it only saves the case. Finish or leave before running its pending
checks under **Assessment coverage & reported issues**. Teaching corrections need
a cited proposal and a separate source check; the original is retained in revision
history. Question retirement requires two consistent blind evidence checks.
Reports and reviews never regrade historical attempts, grant credit, change
readiness, waive objectives, or unlock content. There is no student key editor.

Every scored attempt uses fresh, independently checked questions. A prepared test
that has never been issued stays available; it is not regenerated just because the
page was refreshed. Question count, objective coverage, reasoning skills, difficulty
targets, and single/multiple-answer form remain fixed. Freshness and blind
key/coverage checks still control publication, with automatic recovery on failure.

Use **Begin test**, directly below the current lesson title above the adjustable
workspace panes. A ready test opens immediately without a provider call. Otherwise,
preparation continues and the test opens automatically when ready; there is no second
start action. You can keep studying meanwhile. **Keep studying** withdraws automatic
opening while retaining any prepared test. An explicit pending start survives page
reload on the same course/lesson; background preparation alone never opens a test.

Expand **Prepared tests & material** to see unattempted tests, preparation/attempt
states, and which lessons have been generated. This inventory reads saved records
rather than the recent generation-task list, so an older ready test remains usable.

Opening a lesson automatically prepares its test, the rest of the current chapter,
the current chapter review test, and the next chapter's material. Requested work and
current tests take priority over future chapter preparation. Future lessons stay
private and unintroduced until their prerequisite tests are passed and the lesson
is opened. Reopening an already prepared lesson/test does not regenerate it. This
preparation uses your selected provider and existing usage limits. Cancelled
background work is not silently recreated by other preload completions.

Study panes are hidden during tests. In-flight generation can finish its current
provider request, then pauses at a checkpoint; queued work waits until the test ends.
This avoids discarding already-billed background work to start a ready test. Refresh
restores an already active test and draft. See [the smooth study flow and manual
checks](docs/assessment/smooth-study-flow.md).

Open **Practice question bank** in the course actions to practise previously issued
questions by lesson. Questions enter the bank when issued, including tests left
without submission; generated but unissued questions stay private. Confirmed faulty
items and held-out evaluation forms are excluded. Practice works without a model
call and gives scored feedback, but changes no mastery, unlocks, remediation, learning
gaps, or recall intervals. Study material remains unavailable during either test mode.
Existing attempts and their keys remain unchanged. The technical API purpose
`practice` retains its historical meaning of a scored mastery check; `bank_practice`
is the separate progress-neutral mode.
See [fresh tests and practice validation](docs/assessment/fresh-tests.md).
Only a new objectively successful assessment supplies evidence to resolve a prior
mistake. See the [Section 2 manual checklist](docs/round-01-core-learning/implementation-sections.md#section-2-manual-validation)
and [accessibility validation record](docs/round-01-core-learning/accessibility-section-2.md).

- The plan's sequence is fixed after generation. The backend requires all previous
  concepts to have passed before a new concept can be opened; the tutor cannot
  override this. All previously unlocked concepts remain freely accessible.
- Lesson checks use 2–5 questions, roughly one per 250 words of teaching, with a
  minimum of two and maximum of five. Each saved bank includes a multi-answer question.
  Every selected choice must match the key exactly; there is no partial credit.
  The default pass threshold is 80%, configurable in `.env`.
- Free-text reasoning informs teaching but never alters objective scores. A separate
  blind AI pass solves the bank before publication; conflicting or ambiguous keys
  reject generation. Keys and explanations are hidden until submission.
- Unit, chapter, and course tests revisit completed concepts. Each included concept
  must meet the threshold; a high score elsewhere cannot compensate for a weak one.
  Unit reviews use up to two questions per lesson; chapter/course reviews use one.
  Due recall uses up to two. Selection prioritizes previous mistakes. Untested
  mistakes remain saved until they are successfully revisited. Short checks can
  require every answer to be correct to meet the 80% threshold.
- Missed answers drive a targeted remedial lesson and Socratic dialogue. A failed
  recall flags remediation while preserving previously unlocked access.
- First mastery schedules recall after one day. Successful due retrieval advances
  through 1, 3, 7, 14, 30, and 60 days; same-day practice cannot extend the interval.
  Failure resets it to one day. Intervals are configurable. There are no calendar
  plans, daily study quotas, reminders, or exam-deadline scheduling.

### Notebook, visuals, and optional learning observations

Open **Course notebook** in the main toolbar to write one autosaved notebook for
an entire course, alongside the lesson, teacher and source PDF. The same text is
available from every lesson and the course overview. **Lesson notes & bookmarks**
inside the pane collects existing anchored entries across that course. **Search
this course** searches its unlocked material and personal writing; course export
includes both the shared notebook and its accessible lesson notes/bookmarks.

Notes autosave after a short pause and before app navigation, tests or notebook
export. **Save now** is also available. Concurrent writes are checked by revision;
a conflict keeps the unsaved editor text for copying/merging before reloading the
saved version. Browser storage keeps a temporary recovery copy until saving
succeeds, when available. It contains private note text, not credentials. The
shared document has a 100,000-character editing bound and is learner-authored,
separate from model evidence and objective grading.

Open **Search & notebook** in the sidebar without a selected course to search the
library, or use **Search this course** from the course notebook to search unlocked teaching, source
excerpts, discussions, and personal notes. Bookmark passages, replies, or source
quotations, write lesson notes, and explicitly export a cited Markdown notebook.
Personal notes stay separate from teaching evidence and scoring.

The main toolbar reopens any of four independent panes: material, teacher, source
reference and notebook. Closed panes leave the grid entirely, so remaining panes
share the available space. Wide workspaces show up to four columns; smaller ones
use two columns (a third pane fills the final row) or a single stack. Pane choices
survive refresh. Every study pane, including the notebook, is hidden and unavailable
during tests. On restart, schema version 6 saves a pre-upgrade SQLite snapshot
(`before-course-notebook-*.sqlite3` for version 5) and adds course notebook storage.
Learning archives include course notebook text/revisions; version 2-5 archives
remain importable.

Lessons, tutor replies, and questions safely display a bounded MathML subset,
code blocks, lists, and tables. Unsupported notation remains visible; code never
executes. Expand **Visual explanations** in an open lesson to generate cited,
independently checked diagrams, line charts with data tables, bounded arithmetic
interactives, or original retained PDF pages. Saved visuals appear beside their
relevant lesson passage and are reused on reopening. Original-page snapshots render locally as inline images, with a link
to the original PDF. Keep PDF originals to support them. **Source reference**
is a third independently collapsible pane with document/page selection and an
embedded PDF viewer; it remains visible alongside the lesson and teacher on wide
screens and stacks on smaller screens. For older sources, attach the matching
original from its reference view. All three views are unavailable during tests.
No external raster image-provider integration, cropping, OCR, automatic figure
interpretation, or arbitrary model JavaScript is included. Generated checks improve screening, not factual certainty.

**Optional learning evaluation** prepares three held-out, two-question forms:
immediate, delayed (1-60 days), and transfer. They are single-use, independently
checked, separate from ordinary mastery, and never unlock lessons. The delay is
fixed once generated. A form left unfinished is recorded as missing; transfer
requires the delayed form to be completed. Small personal samples and model
checks do not establish causal improvement or standardized difficulty.

Settings offers opt-in **local active-view study-time measurement**, off initially,
and **Export learning observations**. Timing uses bounded 15-second heartbeats
while the view is visible, focused, and recently active (60-second idle cutoff).
It estimates active-view time, not attention or all study time. Disabling it stops
new records and retains previous observations. The explicit local report uses
anonymous topic labels with scores, missing observations, and optional time;
no text, source titles, identifiers, API keys, or telemetry are sent.
Study material, notebook/search, visuals, generation, and exports stay unavailable
during ordinary and evaluation tests. See the [Section 4 manual checklist](docs/round-01-core-learning/implementation-sections.md#section-4-manual-validation).

### Prototype limits

PDFs must contain extractable text. Select up to 20 files or a PDF folder, preview
the manifest, and exclude unwanted/duplicate files before generation. Limits are
20 MB per file and 40 MB combined. There is no total course character/page or
48-lesson ceiling. Large sources are planned in bounded batches (up to 24,000
characters and 12 page fragments per request), then ordered through a tree of
small summaries into one course. Checked stages are cached for retry/resumption.
Dense pages carry exact text spans so lesson evidence is bounded too. All original
source/page references are preserved; nothing is truncated to fit one request.
Citations identify the original document and page, including same-named files.
Scans need OCR beforehand; diagrams, images, and equation layout are not
automatically interpreted. Large imports make more API calls and can take longer;
provider context limits, configured usage caps, and available local resources
still apply. Background generation can take several minutes. This local job queue
supports one server process; it is not a distributed worker system.

Lessons, tutor explanations, and answer explanations carry page citations whose
quotes are checked against stored evidence. This verifies provenance, not factual
truth or whether a quote adequately supports a claim. External supplementation is
currently limited to up to two introductory Wikipedia extracts per new concept,
with revision links. Missing external evidence is reported explicitly. Broader
research, authoritative-source selection, and stronger contradiction detection
remain future work.

Tests are consistently graded but are **not psychometrically standardized**.
AI-authored questions and their independent checks can both be wrong. Fresh-scenario
checks reduce reuse, but difficulty labels are not empirically calibrated.
Passing is a prototype mastery signal, not proof
of durable understanding. Learning-speed and delayed-recall improvements have
not yet been demonstrated. See [the specification](docs/specification.md) for
decisions, architecture, and evaluation plans.

Accounts, curated libraries, official placement, billing/API-credit purchases,
organizations, and teacher/admin permissions are outside this first version.
A paid gateway can be connected through the compatible adapter; Coeus does not
sell access or handle payments. No open-source license has been selected yet.

### Development

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check backend tests launcher.py
.venv\Scripts\ruff.exe format --check backend tests launcher.py
node --check backend/static/app.js
node --check backend/static/recovery.js
node --check backend/static/quality.js
node --check backend/static/study.js
node --check backend/static/library.js
node --check backend/static/render.js
node --check backend/static/reference.js
node --check backend/static/course-notebook.js
node --check backend/static/layout.js
node --check backend/static/navigation.js
node --test tests/frontend_model_picker.test.cjs
node --test tests/frontend_workspace.test.cjs
```

The tests inject synthetic provider replies and mocked HTTP transports. They do
not use paid API credentials. Real model quality and provider interoperability
must also be evaluated with configured credentials and representative PDFs.


### Round 02 workspace and navigation controls

Pane title bars can be dragged to reorder the workspace. **Arrange pane** also
provides Move earlier/Move later and Narrower/Wider controls. Dividers support
pointer dragging and keyboard Left/Right, Home and End. Rows adapt to available
width, retaining readable pane sizes and using a full-width stack on small screens.
Openness, order and relative widths are saved per course on this browser/device.

Use the workspace preset selector for Reading, Read and discuss, Read and write,
or Source comparison. **Save my layout** stores one personal arrangement for the
course; **My layout** restores it. Reset layout keeps that personal preset. **Focus
pane** temporarily shows one pane and hides secondary utility panels; **Restore
workspace** returns to the previous arrangement. Test mode overrides these controls.

The course outline supports title filtering, Jump to current lesson, expand/collapse
and saved expansion/sidebar position. Course/chapter/unit breadcrumbs orient the
lesson; Previous/Next navigation follows the fixed sequence and explains a locked
next step. The library adds title search, recent/alphabetical/creation sorting,
pins and device-local last-opened information. Filtering keeps the active course
and outline visible. These controls do not unlock topics or alter assessment.

These preferences contain metadata and are outside learning archives. Clearing
browser storage resets them. The [Group 1 checklist](docs/round-02-ui-qol/implementation-groups.md#group-1-manual-validation)
is user-accepted as done on 12 December 2026; the accepted first round remains recorded separately.


### Tutor external references and clearer illustrations

For an outside explanation, check **Look up external references for this reply**,
enter short **Public search keywords**, and send. Lookup uses English/Spanish
Wikipedia and Europe PMC research abstracts; results are explicitly labelled
external and cited separately from uploaded course material. Keywords go to the
public search services. The checkbox resets after sending. It is a per-reply
supplement and does not change an uploaded-only course's generated lessons, strict
progression or scoring. `COEUS_EXTERNAL_RESEARCH=false` still disables lookup.

Saved diagrams now use wrapping relationship cards. Charts include numeric axes,
readable labels and exact-value tables; new visuals also explain their purpose and
how to read them. **Replace illustrations (uses API)** can generate checked
alternatives while keeping existing visuals until replacement succeeds.

Saved tutor replies recover from failed UI refreshes, and late draft events cannot
overwrite a completed reply. Restart the backend and use Ctrl+F5 after updating.
See the [follow-up scope and manual checks](docs/round-02-ui-qol/tutor-and-visual-followups.md).


### When independent assessment checking rejects a generated question

A well-formed disagreement now triggers a bounded targeted rewrite of the disputed
unpublished question slots, followed by another blind check of the full bank. Valid
teaching and unaffected questions are retained. The judge is not coached to accept
an author's key. Persistent disagreement still stops generation; published tests,
mastery and prerequisites are unchanged. Restart after updating, then use **Resume
unfinished stage** on the failed lesson task. No PDF re-upload is needed.
See [recovery details](docs/round-02-ui-qol/assessment-generation-recovery.md).
