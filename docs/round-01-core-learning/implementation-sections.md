# Implementation and manual validation sections

All manual implementation checklists were validated and accepted by the user on
**10 December 2026**, including Sections 1-4, feedback updates, large-course/source
workspace changes, and the course notebook/adaptive pane layout. Checked items
below record the user's blanket confirmation, rather than new agent-observed
browser tests. Browser/version, viewport and assistive-technology details were not
provided. Historical automation limitations remain part of the development record;
they no longer represent an outstanding user-acceptance checkpoint. This is not a
formal accessibility certification or a claim of empirical learning improvement.
Feature scope remains as recorded in [the roadmap](features-for-review.md).

| Section | Scope | Status |
| --- | --- | --- |
| 1 | F01 session recovery, F02 durable generation/streaming, F05 backup/restore/Trash | Validated and accepted by user, 10 December 2026 |
| 2 | F03 protected correction workflow, F04 question quality, F06 accessibility, F07 dashboard | Validated and accepted by user, 10 December 2026 |
| 3 | F08 adaptation, F09 misconceptions, F10 review queue, F11 usage limits, F12 evidence | Validated and accepted by user, 10 December 2026 |
| 4 | F14 notebook/search, F15 technical rendering, F16A multi-PDF import, F17 launcher, F18 evaluation, F19 visual course explanations | Validated and accepted by user, 10 December 2026 |

F13 remains a future manager-only feature. Original F16 OCR/figure interpretation
remains deferred. Section 2 must satisfy the roadmap's anti-gaming conditions before
correction reports can affect future assessment material.

## Section 1 manual validation

Implemented on 8 December 2026. Start the server using the README command with a
single worker. Use a disposable course for permanent deletion and restore checks.
Keep an exported archive of any learning history you want to retain.

- [x] **Lesson recovery (F01):** open a lesson, scroll its reading panel, type an
  unsent teacher message, and wait for “Draft saved locally.” Refresh or restart
  the server and reopen the lesson. The message and reading position should return.
  From the library, **Resume …** should open the last lesson. Open another lesson
  and confirm it has its own draft and position.
- [x] **Test recovery (F01):** start a test, select some choices and write reasoning.
  Refresh after a moment. The same attempt, choices, and reasoning should return;
  the teacher, content, settings, and generation panel remain unavailable. Recovery
  must not grade or unlock anything. Submit normally and confirm the result remains
  visible. Leaving a test discards its draft without grading it.
- [x] **Background course and lesson generation (F02):** upload a small text PDF.
  Open **Generation tasks** to see stages and status. Refresh during generation;
  the task should remain visible. Submitting the same PDF/goal in two tabs should
  reuse the job. A finished course has **Open course**. Opening a new lesson queues
  its generation while allowing navigation elsewhere.
- [x] **Cancellation and restart (F02):** cancel an active job and explicitly resume
  it. Completed validated stages should be reused. Stop the server during an active
  generation and restart it: that running job should show **interrupted** and wait
  for **Resume unfinished stage**. Jobs still queued when the server stopped may
  start normally. A test cannot start while generation is queued or running.
- [x] **Teacher streaming (F02):** send a message using a configured provider. A
  draft reply appears progressively when supported and is marked as awaiting
  source checks. Only the validated final reply enters the saved conversation.
  Refresh while waiting: the saved job should reconnect. Cancellation/failure
  should leave a recoverable task. Provider cancellation may still incur charges.
- [x] **Trash (F05):** delete a disposable course, find it under **Backups & Trash**,
  and restore it. Lessons, transcript, and progress should survive. Permanent
  deletion is available only in Trash and asks for confirmation. Re-uploading an
  identical trashed course should direct you to restore it.
- [x] **Archive round trip (F05):** download a learning archive, preview it, and
  check the counts before confirming replacement. Restoring should recover course
  sources, lessons, transcripts, attempts, mastery, drafts, and jobs. Try a corrupt
  file: the existing library must remain unchanged. Current provider keys and
  connection preferences should remain configured; archives exclude both.
- [x] **Safety copies (F05):** check `data/backups/` for the archive saved before
  replacement. Existing prototype databases also get a SQLite snapshot before
  their first Section 1 schema upgrade. Keep these files private along with exports.

Archives are versioned ZIPs with a checksum, staged database validation, and a
transactional replacement. Restored unfinished jobs require explicit resumption.
The archive limit is 100 MB (including expanded contents). Appearance preferences
remain in the browser and are outside the learning archive. A single local process
and one Uvicorn worker are supported; parallel server workers are not supported.

Automated validation covers the APIs, restart recovery, concurrent request
deduplication, cancellation, provider streaming transports, clean-install restore,
credential exclusion, migration snapshots, and simulated frontend recovery. Live
provider checks and visual browser validation were left to manual testing,
subsequently accepted by the user on 10 December 2026.
Verification: 79 Python tests and 12 JavaScript tests pass, with lint, formatting,
and JavaScript syntax checks passing.

All four implementation sections and their follow-ups are accepted by the user.
F19 belongs in Section 4 because it builds on Section 3's source/PDF retention
and Section 4's safe technical rendering. It illustrates course subject matter;
F07's progress dashboard serves a different purpose.

## Section 2 manual validation

Restart the local server before testing so the schema and new API routes load.
Section 1 archives remain importable; the upgrade creates a pre-migration SQLite
snapshot in `data/backups/`. Use a disposable course for correction checks.

- [x] **Progress dashboard (F07):** open a course and inspect **Your next step** and
  **Learning evidence and prerequisites**. An unopened topic is Unlocked; opening
  it makes it In progress. A later locked lesson names the preceding unpassed
  lessons. After passing, a topic is Passed, with evidence still limited until
  delayed recall. A due topic is Needs review while retaining its passed status
  and access to previously unlocked material. Mistakes take priority over new work.
- [x] **Requirements before testing (F07):** the course dashboard states the passing
  threshold, exact-set scoring, and per-concept requirement. Lesson checks show
  the question count. Short checks can require every answer to meet the threshold.
- [x] **Checked alternatives (F04):** take and submit or leave a lesson test. Expand
  **Assessment coverage & reported issues**, choose **Prepare checked alternatives**,
  and follow its job. A successful job adds one reserve version per required slot.
  The next test prefers unseen versions while preserving objective, skill,
  difficulty target, number of questions, and multi-answer requirements. Issued
  tests stay fixed. After reserve exhaustion, checked versions can repeat.
- [x] **False report (F03):** report a lesson passage, saved teacher reply, or issued
  test question. Repeating a report on the same version returns the same case.
  Reporting every difficult question or demanding a pass must not alter scores,
  keys, thresholds, mistakes, readiness, or access. The report's description is
  recorded but excluded from both verifier prompts. A review without consistent
  source-supported findings ends Inconclusive without assessment changes.
- [x] **Reporting during tests (F03/F06):** a question's Report an issue button opens
  only a category/description form. Saving it does not start review during the
  test, disclose an answer, or enable course material. Finish or leave the test,
  then run its pending check from the lesson's reported issues controls.
- [x] **Verified correction (F03):** report a known defective passage or item in a
  disposable course. Teaching corrections require a cited proposal and a separate
  check; revision history retains the original. A question defect requires two
  consistent blind checks. Confirmed versions retire from future selection only;
  old results stay unchanged. If a slot lacks an eligible version, testing must
  stop until **Prepare checked alternatives** produces a verified replacement.
  Failed jobs can be resumed from Generation tasks. A new successful assessment,
  rather than a report or model opinion, supplies evidence for clearing mistakes.
- [x] **Keyboard and focus (F06):** use Tab/Shift+Tab/Enter/Space/Escape through course
  creation, settings, lesson panels, citations, discussion, reporting, and a test.
  The skip link reaches the workspace. Settings and report dialogs restore focus
  to their opener; citation closure returns to its source button. Test start and
  completion focus the test heading and result heading. Hidden study panels and
  the progress dashboard must not receive focus during a test.
- [x] **Reflow and assistive technology (F06):** inspect light/dark themes and each
  accent, 200% zoom, a 320 CSS-pixel viewport, and desktop split panes. Check for
  clipped controls and unwanted page-wide horizontal scrolling. With a screen
  reader, verify named controls, question grouping, dialog boundaries, status
  announcements, and result focus. Streaming should not announce every token or
  reread the entire transcript. Test reduced-motion settings. Record browser,
  viewport, assistive technology, and any failures in the accessibility record.
- [x] **Recovery regression:** export/restore a library with alternatives, a report,
  and a completed review. Question versions and correction history should survive,
  as should Section 1 drafts, attempts, credentials, and Trash behavior.
- [x] **Feedback colors:** submit a test with a correct selection, an incorrect
  selection, and a missed correct answer. Verify green/red/amber styling and
  explicit labels in light and dark themes. Unselected incorrect options remain
  neutral. Historical feedback uses the same presentation.
- [x] **Task visibility:** minimize and dismiss both running and finished tasks.
  Refresh and confirm individual choices persist. Show dismissed tasks restores
  them; dismissing running work must not cancel it. Minimize panel keeps it hidden
  during polling; Generation tasks in the sidebar opens it again.
- [x] **Sidebar outline:** open a lesson and find its course contents directly under
  the active course in the left sidebar. Collapse/expand the outline, chapters,
  and units. The current lesson is highlighted and its branch opens on navigation.
  The outline stays unavailable during tests. Check narrow screens and long titles.

Implementation details and verification limits are in
[the Section 2 accessibility record](accessibility-section-2.md) and
[the changelog](../../CHANGELOG.md). AI review is a quality screen, not proof of
correctness or calibrated question difficulty. Local machine owners can modify
their own database/code; institutional tamper resistance remains outside scope.
Section 2, including its manual checklist, was accepted in the user's all-section
validation on 10 December 2026. Historical browser-tool limitations are retained
in the accessibility record.

## Section 3 manual validation

Restart the local server to load the schema upgrade and routes. A pre-upgrade
snapshot is saved in `data/backups/`. Use a small text PDF and a disposable course.
No live provider calls were made during automated implementation checks.

- [x] **Teaching modes (F08):** open a lesson and try each Teaching style: adaptive,
  concise explanation, worked example, and harder application. Questions should
  address demonstrated gaps rather than repeat a checklist. A strong explanation
  can cover several criteria; readiness should lead to a test recommendation.
  Harder examples must stay within the unlocked objective. Test length, thresholds,
  prerequisite gates, and the fixed course sequence must not change with style.
  Interrupt a reply and resume it: its original style should be retained.
- [x] **Learning gaps (F09):** fail a check with written reasoning, then expand
  **Learning gaps & teaching hypotheses** in the lesson. Inspect the question,
  reasoning, and dated test references. Annotate or dispute an inference: grades,
  mistakes, and mastery must remain unchanged. Ask the teacher about related errors
  across unlocked lessons; if it proposes a common cause, inspect the linked evidence.
  Passing fresh aligned questions can resolve the gap while retaining its history.
  Discussion-only hypotheses remain uncertain without assessment evidence.
- [x] **Review batch (F10):** open **Review queue** from the sidebar. Mistakes take
  priority, followed by due retrieval. Check reasons, last-check dates, and interval
  rules. Review links open remediation or a due recall check. Defer one topic or
  the remaining queue, then return it. No date, score, or interval should change
  from deferral. Previously unlocked lessons remain accessible, while an unpassed
  prerequisite still blocks new material. No calendar schedule or reminder is created.
- [x] **Connection and limits (F11):** in Settings, use **Load usage & limits** for
  the selected connection before editing. A connection check makes a small billed
  request (128 output-token budget per attempt, bounded schema repairs). Import
  performs this check before queuing document generation. Invalid credentials,
  endpoint/model incompatibility, and invalid JSON should stop that flow clearly.
  Changing the selected connection must require loading its own limits again.
- [x] **Usage accounting (F11):** compare reported input/output counts and request
  records after a teacher reply or lesson generation. Repairs should appear as
  separate provider calls. Cached stages must not add usage. Configure prices per
  million tokens and a currency/source/date note: estimates use the prices in force
  for that request, never live vendor prices. Missing usage/prices should remain
  unknown. Historical currency units must not be relabeled after a currency change.
- [x] **Limit behavior (F11):** set a small token cap or zero estimated spending cap
  (the latter needs both prices). Once reached, the next call—including a repair—
  should stop. A running call can still exceed the cap. Unknown or unfinished usage
  must block subsequent capped calls until you review settings or explicitly start
  a new accounting period. Reset retains history and does not change vendor bills.
  A learning archive restore must not reset spending counters or local limits.
- [x] **Source policy and retention (F12):** create a course with **Uploaded sources
  only** and verify no supplementary research is requested. The same PDF/goal with
  a different policy should be a distinct course. Enable private original-PDF
  retention if wanted; the default is off. For an older source, attach the matching
  PDF in the evidence viewer. A different PDF should be rejected without changing
  any stored source. Existing extracted text is never replaced by attachment.
- [x] **Evidence viewer (F12):** open a citation. Check source type, original page,
  highlighted exact quotation, and surrounding text. Retained PDFs should open at
  the cited page, embedded or in the browser's separate native viewer. Rendering
  depends on the installed PDF viewer; text evidence remains available regardless.
  On an issue with multiple citations, choose **Compare cited evidence** and inspect
  sources side by side. Conflicts/uncertainty must remain explicit rather than
  being silently resolved. An exact quotation proves provenance, not factual truth.
- [x] **Test and recovery regression:** begin a test while a source viewer/review
  queue is open. Study panels should hide, embedded PDFs should unload, and evidence,
  gaps, review, and usage APIs should remain study-locked. Export/restore an archive
  with gaps, review deferrals, teaching modes, and retained PDF assets. These learning
  records should survive while the machine's usage ledger/limits remain unchanged.
  The app cannot revoke source files or external tabs the learner already owns.

Scope boundaries: adaptive coaching does not dynamically shorten graded tests or
restructure the plan. Recall uses the existing interval method. Review deferral is
manual and indefinite until returned. Local usage limits are not guaranteed vendor
billing caps; missing prices, cache billing differences, and provider context limits
are disclosed rather than guessed. Original PDFs increase local/private archive
size, subject to the existing 100 MB archive limit. OCR/figure interpretation remains
deferred. Institutional tamper resistance and authenticated roles remain out of scope.

Automated validation: 110 Python and 20 JavaScript tests pass, including cross-topic
gap links, annotation invariants, review deferral, bounded probes, caps on repair
calls, streaming usage, unknown usage, currency history, PDF matching, Unicode quote
highlighting, study locks, and archive/ledger separation. Browser and screen-reader
checks were left to the user because of the recorded Windows browser automation
limitation; all manual sections are now user-validated.
Section 4 and its follow-ups were subsequently implemented and accepted by the
user on 10 December 2026.


## Section 4 manual validation

Implemented on 9 December 2026. Stop the previous server and restart with the
launcher or README command. A schema-4 database receives a consistent
`data/backups/before-section-4-*.sqlite3` snapshot before migration. Export a
learning archive before updating. See the [launcher/update instructions](../../README.md#local-launcher-and-updates).
No paid provider calls were made during automated checks; generation below uses
your configured provider and existing usage limits.

- [x] **Multi-PDF/folder import (F16A):** choose two small text PDFs or a folder,
  uncheck unwanted files, and use **Preview selected PDFs** before creating the
  course. Review paths, size, pages, duplicates, and extraction warnings. Exact
  duplicate files and invalid PDFs must prevent generation until excluded. Try
  different documents with the same filename: each citation must distinguish the
  document and retain its original page number. Inspect coverage from both files.
  Repeating an unchanged import/goal/policy should reuse the saved course. A
  single-PDF import must also reuse a course created through the previous flow.
- [x] **Provenance and original pages (F12/F16A):** opt into retaining originals,
  generate/open a lesson, and open citations from each document. The PDF viewer
  should open the correct original document/page, rather than a merged page index.
  Repeating the import with retention enabled may attach originals to an existing
  course. No OCR or automated figure interpretation is provided.
- [x] **Notebook/search (F14):** open **Search & notebook** in the sidebar. Search
  an unlocked passage, source excerpt, or saved discussion; follow its context
  link. Bookmark a passage, teacher message, and source quotation. Add, edit, and
  delete a personal note; export Markdown and inspect original-document/page
  citations and snapshot text. Refresh and verify persistence. Personal notes
  must not change tutor evidence, scores, or access. Locked and trashed material
  must not appear in results or export.
- [x] **Technical presentation (F15):** inspect a fraction, multiline equation,
  fenced code sample, list, and comparison table in teaching and assessment.
  Mathematical notation has a text alternative; unsupported syntax remains
  visible. Code is labelled and never executed. Test desktop, narrow viewports,
  light/dark themes, zoom, keyboard navigation, and screen-reader MathML behavior.
  HTML-looking text must remain literal and must not create active elements.
- [x] **Visual explanations (F19):** expand **Visual explanations** in an open
  lesson and generate illustrations. Inspect explanatory captions, source links,
  generated/original labels, and text alternatives. Depending on the subject and
  available evidence, results may include a diagram, a line chart with data table,
  a bounded arithmetic interactive, or an original retained PDF page. Move an
  interactive slider and compare the numerical output/table. Reopen the lesson:
  saved visuals should return without another provider call. An independent
  failed source/numerical check must leave no published illustration.
- [x] **Optional evaluation (F18):** expand **Optional learning evaluation**, select
  a 1-60 day delay, and prepare the checked protocol. Complete its immediate form.
  Compare mastery, prerequisites, ordinary mistakes, and recall dates before and
  after: they must remain unchanged. The delayed form stays unavailable until
  the stated date; transfer follows a completed delayed form. Each two-question
  form is single-use, including a form left unfinished. The delay is fixed once
  generated. Do not fast-forward the database for a real learning observation.
- [x] **Missing observations and privacy (F18):** leave an evaluation form and
  download **Export learning observations** from settings. Missing scores should
  remain null, with observed/left indicators. The report uses anonymous topic
  labels and contains no source text, titles, IDs, transcripts, or keys. It is an
  explicit local download; nothing is sent as telemetry. Small personal samples
  are descriptive evidence, not proof of improvement or calibrated test difficulty.
- [x] **Opt-in active time (F18):** tracking starts disabled. Enable it in settings,
  study a lesson, and inspect the evaluation view/export after several heartbeats.
  Hide the tab, move focus away, or stop interacting for over a minute: detected
  inactive periods should stop accumulating. Disable tracking and verify no new
  time is recorded. Time is a conservative active-view estimate with 15-second
  heartbeat granularity, not measured attention or total study time. Existing
  measurements are retained when tracking is disabled.
- [x] **Test restrictions:** while any ordinary or evaluation test is active,
  notebook/search, study content, chat, source viewers, visual embeds, generation,
  and exports must be unavailable. Refresh to check the same restriction. Finish
  or leave the test and confirm normal navigation returns. Opted-in timing may
  submit bounded metadata during the test without exposing study material.
- [x] **Archive round trip:** export/restore a library containing a multi-PDF course,
  a cited bookmark, personal notes, a visual, an evaluation, and recorded time.
  Confirm all return with citations and test state intact. Current local timing
  consent must remain unchanged by restore, as must usage/spending accounting and
  credentials. Older version-2/3/4 learning archives remain importable.
- [x] **Launcher (F17):** after the one-time setup, run `Launch Coeus.cmd` on Windows
  or the Python launcher. It should report readiness, open the local app, and
  reopen the same profile when already running in its port range. `--check` must
  neither start a server nor open a browser; `--no-browser` suppresses opening.
  A second server using the same profile must fail before recovering jobs or
  migrating data. Stop with Ctrl+C; follow the README rollback procedure with a
  separate profile if needed.

Boundaries: safe application-owned SVG/data renderers and original PDF pages are
provided; no external raster-generation integration, cropped-figure extraction,
OCR, vision model, arbitrary JavaScript, or programming sandbox was added. The
MathML renderer supports a bounded subset, not full TeX. Automated source/key
checks are quality screens, not guarantees. Evaluation is opt-in and separate
from ordinary mastery; unseen forms can still have model-quality limitations.
Import previews are private local staging data, excluded from learning archives;
previews older than a day are removed on the next preview. Resumable generation
jobs retain their own required upload payload until successful completion.

Browser/native-PDF and screen-reader checks were delegated to manual testing under
the recorded browser-tool limitation and are included in the user's acceptance. Automated checks cover provenance, locked/test access,
archive round trips, rejected visual formulas/checks, one-use evaluation/due dates,
unchanged mastery, time replay bounds, profile exclusivity, and simulated frontend
rendering/flow. See the changelog for the final automated test counts.


## Large-course and reading-workspace follow-up validation

Restart after installing the updated `requirements.txt` (PDFium/Pillow enable local
page snapshots). Prior Section 4 checks still apply; this follow-up supersedes the
original total character/page and course-size limits.

- [x] Select the Planetologia folder: non-PDF files such as `Examen.docx` should
  remain listed but unchecked. Its ten PDFs should preview successfully: 90 pages,
  234,883 characters, planned in 16 bounded batches with all extracted text retained.
  The actual folder was checked read-only; no live provider call was made for it.
- [x] Generate that import with your chosen provider. It should produce one course,
  retain each document/original page identity, and use multiple saved planning
  stages. Cancel/retry a disposable import: completed validated stages should be
  reused. Large jobs still obey your spending limits and may cost more than small
  ones. Local resources, 20-file/20-MB-per-file/40-MB upload safeguards still apply.
- [x] Start course/lesson/tutor/visual generation with the task panel minimized.
  It must stay minimized through polling and completion. Sidebar counts identify
  active work or attention needed. Open the panel manually: new task details start
  collapsed; expanding/dismissing remains independent of cancellation.
- [x] In a lesson with saved visuals, inspect the relevant passages without opening
  Visual explanations. Diagrams/charts/interactives should appear inline. Original
  page visuals should be images, with source labels, captions, alternatives and a
  link to the original page. Older saved visuals use citation-based placement.
- [x] Open **Source reference**, select a cited document and page, and browse the
  retained PDF while reading and chatting. Citation links should open this pane.
  Collapse each of the three panes independently, refresh, and test narrow layouts.
  An older source without its PDF should offer matching-file attachment.
- [x] Begin a test with the reference pane and a snapshot visible. Study panes must
  become hidden/inert, PDF embeds and snapshot nodes must unload, and direct image
  requests must be refused. After submission/leaving, reopen the same reference
  and verify saved illustrations return. Native PDF, keyboard, screen-reader and
  visual reflow checks were manual under the recorded browser-tool limitation;
  the user has accepted this checklist.

Automated regression adds lossless dense-page partitioning, three-level summary
ordering beyond old course caps, omitted-group rejection, stage-cache recovery,
large single/multi-PDF provenance/spans, snapshot bounds/access/Trash/test gates,
reference-pane isolation, inline placement, background task defaults and unsupported
folder-file exclusion. Final counts are recorded in the changelog.


## Course notebook and pane layout validation

Implemented on 10 December 2026. Stop the old server and restart to apply schema 6.
A version-5 profile gets `data/backups/before-course-notebook-*.sqlite3` before the
migration. Course notes also travel in new learning archives; older archives remain
importable and have no course-wide document unless one was saved in that version.

- [x] Open **Course notebook** from the main toolbar or sidebar while a course is
  selected. Write notes, pause, and confirm the saved status. Navigate to another
  lesson and the course overview: the same document must remain. Another course
  has its own document. Personal notes never change mastery or teaching evidence.
- [x] Expand **Lesson notes & bookmarks across this course**. See entries from
  unlocked lessons with their context links/citations; locked/trashed material
  remains excluded. Search this course and export the notebook: both shared
  writing and accessible lesson entries should be included, with no other course.
- [x] Type and immediately follow an in-app lesson link, start a test, or export:
  the latest writing should save first. Refresh after an unsaved/failed save:
  available device-local recovery should restore the text. If browser storage is
  unavailable, use Save now and confirm saved status before leaving.
- [x] Open the same course notebook in two tabs, edit/save one, then save an older
  edit in the other. The stale edit must not overwrite saved notes; the UI retains
  unsaved text for copying/merging, including recovery after refresh. **Reload saved
  version** asks before discarding the editor text. Check the saved text afterward.
- [x] Try combinations of all four panes. Closing teacher, material, reference or
  notebook must remove it from the grid and give other open panes the available
  space; reopen using the toolbar. All closed shows a helpful message. Refresh
  preserves choices. Keyboard focus should return to a closed pane's toolbar button.
- [x] Resize the workspace: wide views can show four columns, medium views use two,
  and narrow views stack. With three open panes in a two-column view, the final
  pane fills the row. Check light/dark themes, zoom and long document/note titles.
- [x] Start an ordinary or evaluation test with the notebook open. All four panes
  and their controls must be unavailable. Finish/leave the test and reopen the
  notebook to confirm notes remain intact. Direct notebook API reads/writes and
  exports remain refused during a test.
- [x] Export/restore an archive with course notes, then use Trash/restore on a
  disposable course: its document and anchored notes should return. Confirm an
  older version-5 archive can still be previewed and restored.

Automated checks cover all 16 pane combinations, notebook autosave/reload/conflict
recovery, save-before-test ordering, course isolation, search/export, archive
compatibility, migration backup, Trash/permanent deletion and test locks. Live CSS
layout, native PDF, keyboard and screen-reader checks were manual under the
recorded browser-tool limitation; the user has accepted this checklist.
