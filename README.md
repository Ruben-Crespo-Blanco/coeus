# coeus


Coeus is a Learning Management System with a workflow based on the best learning science knowledge available. It has a fastAPI-based backend and will guide the student through the content in an orchestrated method to maximize learning depth and speed. Learning is tested regularly to induce the use of active recall and active learning based on the mistakes on the tests. Spaced repetition is automatically handleded upon login, and the student is handheld the whole way through learning.

A student can upload a file of content of their choosing, or have access to a pre-curated content library based on standard educational content based on their chosen level, or on the level the platform find they are at by evaluation. The content will be read by an agent that will divide it into discrete units, generate custom lessons following the socratic method, and generate standardised multiple choice exams to objectively evaluate the progress of the student. The dominion of the matter is determined by the evaluation, and the contents and topics of the questions of the each exam is based on spaced repetition, active learning and active recall.

Still in construction.

Approved roadmap and deferred items: [feature decisions and implementation sequence](docs/features-for-review.md).
Implementation checkpoints: [four sections and manual validation](docs/implementation-sections.md).
Changes: [changelog](CHANGELOG.md).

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
to Wikipedia; disable it with `COEUS_EXTERNAL_RESEARCH=false`.

Bind to loopback only. This prototype has no authentication or tenant isolation.
Courses, extracted source text, conversations, and test history are stored in
`data/coeus.sqlite3`, excluded from Git. Background jobs retain uploaded PDF bytes
until success so failed or interrupted work can resume; successful jobs discard
their raw upload. Citations open the stored page text. The legacy `backend/coeus.db` is untouched
and is not used by the prototype.

### Saved content and development diagnostics

The frontend queues course plans, lessons, and teacher replies as durable local
jobs. **Generation tasks** shows stages, cancellation, resumption, and finished
course links. Refreshing does not cancel generation. A job interrupted while
running requires explicit resumption after restart; validated stages are reused.
Only one generation job runs at a time. Use one server process/Uvicorn worker.
Checked alternatives and independent issue reviews use the same job controls.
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
issue reports, and correction history are included;
API keys, connection preferences, and browser appearance preferences are excluded.
Current saved credentials remain configured after restore. The archive limit is
100 MB. Treat archives and automatic backups as private learning records.
Deleting a course moves it to Trash; restore preserves its history. Permanent
deletion requires a separate confirmation and does not erase existing backups.
The first Section 1 schema upgrade saves a consistent SQLite snapshot before
migration. See the [manual checklist](docs/implementation-sections.md#section-1-manual-validation).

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
repairs with specific failed-field feedback before generation stops. Transport
failures are not automatically retried. Known DeepSeek models use non-thinking
mode and an explicit output budget for these structured generation tasks.

### Learning rules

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

Use **Prepare checked alternatives** in the lesson's coverage controls to generate
a small reserve at additional provider cost. Alternatives must retain their slot's
objective, skill, difficulty target, and single/multiple-answer form, pass duplicate
checks, and pass independent solving and coverage checks. Tests prefer unseen
versions within fixed slots. A confirmed faulty version is excluded from future
tests; if its slot has no eligible version, testing stops until a checked
replacement is prepared. Issued attempts retain their exact versions and keys.
Only a new objectively successful assessment supplies evidence to resolve a prior
mistake. See the [Section 2 manual checklist](docs/implementation-sections.md#section-2-manual-validation)
and [accessibility validation record](docs/accessibility-section-2.md).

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

### Prototype limits

PDFs must contain extractable text: maximum 20 MB, 150 pages, and 120,000 extracted
characters. Scans need OCR beforehand; diagrams, images, and equation layout are
not interpreted. Larger documents should be split before uploading. Plans contain
at most 48 concepts. Background generation can take several minutes. This local
job queue supports one server process; it is not a distributed worker system.

Lessons, tutor explanations, and answer explanations carry page citations whose
quotes are checked against stored evidence. This verifies provenance, not factual
truth or whether a quote adequately supports a claim. External supplementation is
currently limited to up to two introductory Wikipedia extracts per new concept,
with revision links. Missing external evidence is reported explicitly. Broader
research, authoritative-source selection, and stronger contradiction detection
remain future work.

Tests are consistently graded but are **not psychometrically standardized**.
AI-authored questions and their independent checks can both be wrong. The small
reserve can repeat after exhaustion, and difficulty labels are not empirically
calibrated. Repetition can reward memorization. Passing is a prototype mastery signal, not proof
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
.venv\Scripts\ruff.exe check backend tests
.venv\Scripts\ruff.exe format --check backend tests
node --check backend/static/app.js
node --check backend/static/recovery.js
node --check backend/static/quality.js
node --test tests/frontend_model_picker.test.cjs
node --test tests/frontend_workspace.test.cjs
```

The tests inject synthetic provider replies and mocked HTTP transports. They do
not use paid API credentials. Real model quality and provider interoperability
must also be evaluated with configured credentials and representative PDFs.
