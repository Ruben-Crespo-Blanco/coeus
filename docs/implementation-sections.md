# Implementation and manual validation sections

Each section is completed and checked before stopping for manual validation. Later
sections remain planned until the user asks to continue. Feature approval remains
as recorded in [the roadmap](features-for-review.md).

| Section | Scope | Status |
| --- | --- | --- |
| 1 | F01 session recovery, F02 durable generation/streaming, F05 backup/restore/Trash | Accepted by user |
| 2 | F03 protected correction workflow, F04 question quality, F06 accessibility, F07 dashboard | Implemented; manual/browser validation pending |
| 3 | F08 adaptation, F09 misconceptions, F10 review queue, F11 usage limits, F12 evidence | Planned |
| 4 | F14 notebook/search, F15 technical rendering, F16A multi-PDF import, F17 launcher, F18 evaluation, F19 visual course explanations | Planned |

F13 remains a future manager-only feature. Original F16 OCR/figure interpretation
remains deferred. Section 2 must satisfy the roadmap's anti-gaming conditions before
correction reports can affect future assessment material.

## Section 1 manual validation

Implemented on 8 December 2026. Start the server using the README command with a
single worker. Use a disposable course for permanent deletion and restore checks.
Keep an exported archive of any learning history you want to retain.

- [ ] **Lesson recovery (F01):** open a lesson, scroll its reading panel, type an
  unsent teacher message, and wait for “Draft saved locally.” Refresh or restart
  the server and reopen the lesson. The message and reading position should return.
  From the library, **Resume …** should open the last lesson. Open another lesson
  and confirm it has its own draft and position.
- [ ] **Test recovery (F01):** start a test, select some choices and write reasoning.
  Refresh after a moment. The same attempt, choices, and reasoning should return;
  the teacher, content, settings, and generation panel remain unavailable. Recovery
  must not grade or unlock anything. Submit normally and confirm the result remains
  visible. Leaving a test discards its draft without grading it.
- [ ] **Background course and lesson generation (F02):** upload a small text PDF.
  Open **Generation tasks** to see stages and status. Refresh during generation;
  the task should remain visible. Submitting the same PDF/goal in two tabs should
  reuse the job. A finished course has **Open course**. Opening a new lesson queues
  its generation while allowing navigation elsewhere.
- [ ] **Cancellation and restart (F02):** cancel an active job and explicitly resume
  it. Completed validated stages should be reused. Stop the server during an active
  generation and restart it: that running job should show **interrupted** and wait
  for **Resume unfinished stage**. Jobs still queued when the server stopped may
  start normally. A test cannot start while generation is queued or running.
- [ ] **Teacher streaming (F02):** send a message using a configured provider. A
  draft reply appears progressively when supported and is marked as awaiting
  source checks. Only the validated final reply enters the saved conversation.
  Refresh while waiting: the saved job should reconnect. Cancellation/failure
  should leave a recoverable task. Provider cancellation may still incur charges.
- [ ] **Trash (F05):** delete a disposable course, find it under **Backups & Trash**,
  and restore it. Lessons, transcript, and progress should survive. Permanent
  deletion is available only in Trash and asks for confirmation. Re-uploading an
  identical trashed course should direct you to restore it.
- [ ] **Archive round trip (F05):** download a learning archive, preview it, and
  check the counts before confirming replacement. Restoring should recover course
  sources, lessons, transcripts, attempts, mastery, drafts, and jobs. Try a corrupt
  file: the existing library must remain unchanged. Current provider keys and
  connection preferences should remain configured; archives exclude both.
- [ ] **Safety copies (F05):** check `data/backups/` for the archive saved before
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
provider checks and visual browser validation remain manual.
Verification: 79 Python tests and 12 JavaScript tests pass, with lint, formatting,
and JavaScript syntax checks passing.

Section 1 accepted by the user. Section 2 is the current implementation checkpoint.
F19 belongs in Section 4 because it builds on Section 3's source/PDF retention
and Section 4's safe technical rendering. It illustrates course subject matter;
F07's progress dashboard serves a different purpose.

## Section 2 manual validation

Restart the local server before testing so the schema and new API routes load.
Section 1 archives remain importable; the upgrade creates a pre-migration SQLite
snapshot in `data/backups/`. Use a disposable course for correction checks.

- [ ] **Progress dashboard (F07):** open a course and inspect **Your next step** and
  **Learning evidence and prerequisites**. An unopened topic is Unlocked; opening
  it makes it In progress. A later locked lesson names the preceding unpassed
  lessons. After passing, a topic is Passed, with evidence still limited until
  delayed recall. A due topic is Needs review while retaining its passed status
  and access to previously unlocked material. Mistakes take priority over new work.
- [ ] **Requirements before testing (F07):** the course dashboard states the passing
  threshold, exact-set scoring, and per-concept requirement. Lesson checks show
  the question count. Short checks can require every answer to meet the threshold.
- [ ] **Checked alternatives (F04):** take and submit or leave a lesson test. Expand
  **Assessment coverage & reported issues**, choose **Prepare checked alternatives**,
  and follow its job. A successful job adds one reserve version per required slot.
  The next test prefers unseen versions while preserving objective, skill,
  difficulty target, number of questions, and multi-answer requirements. Issued
  tests stay fixed. After reserve exhaustion, checked versions can repeat.
- [ ] **False report (F03):** report a lesson passage, saved teacher reply, or issued
  test question. Repeating a report on the same version returns the same case.
  Reporting every difficult question or demanding a pass must not alter scores,
  keys, thresholds, mistakes, readiness, or access. The report's description is
  recorded but excluded from both verifier prompts. A review without consistent
  source-supported findings ends Inconclusive without assessment changes.
- [ ] **Reporting during tests (F03/F06):** a question's Report an issue button opens
  only a category/description form. Saving it does not start review during the
  test, disclose an answer, or enable course material. Finish or leave the test,
  then run its pending check from the lesson's reported issues controls.
- [ ] **Verified correction (F03):** report a known defective passage or item in a
  disposable course. Teaching corrections require a cited proposal and a separate
  check; revision history retains the original. A question defect requires two
  consistent blind checks. Confirmed versions retire from future selection only;
  old results stay unchanged. If a slot lacks an eligible version, testing must
  stop until **Prepare checked alternatives** produces a verified replacement.
  Failed jobs can be resumed from Generation tasks. A new successful assessment,
  rather than a report or model opinion, supplies evidence for clearing mistakes.
- [ ] **Keyboard and focus (F06):** use Tab/Shift+Tab/Enter/Space/Escape through course
  creation, settings, lesson panels, citations, discussion, reporting, and a test.
  The skip link reaches the workspace. Settings and report dialogs restore focus
  to their opener; citation closure returns to its source button. Test start and
  completion focus the test heading and result heading. Hidden study panels and
  the progress dashboard must not receive focus during a test.
- [ ] **Reflow and assistive technology (F06):** inspect light/dark themes and each
  accent, 200% zoom, a 320 CSS-pixel viewport, and desktop split panes. Check for
  clipped controls and unwanted page-wide horizontal scrolling. With a screen
  reader, verify named controls, question grouping, dialog boundaries, status
  announcements, and result focus. Streaming should not announce every token or
  reread the entire transcript. Test reduced-motion settings. Record browser,
  viewport, assistive technology, and any failures in the accessibility record.
- [ ] **Recovery regression:** export/restore a library with alternatives, a report,
  and a completed review. Question versions and correction history should survive,
  as should Section 1 drafts, attempts, credentials, and Trash behavior.
- [ ] **Feedback colors:** submit a test with a correct selection, an incorrect
  selection, and a missed correct answer. Verify green/red/amber styling and
  explicit labels in light and dark themes. Unselected incorrect options remain
  neutral. Historical feedback uses the same presentation.
- [ ] **Task visibility:** minimize and dismiss both running and finished tasks.
  Refresh and confirm individual choices persist. Show dismissed tasks restores
  them; dismissing running work must not cancel it. Minimize panel keeps it hidden
  during polling; Generation tasks in the sidebar opens it again.
- [ ] **Sidebar outline:** open a lesson and find its course contents directly under
  the active course in the left sidebar. Collapse/expand the outline, chapters,
  and units. The current lesson is highlighted and its branch opens on navigation.
  The outline stays unavailable during tests. Check narrow screens and long titles.

Implementation details and verification limits are in
[the Section 2 accessibility record](accessibility-section-2.md) and
[the changelog](../CHANGELOG.md). AI review is a quality screen, not proof of
correctness or calibrated question difficulty. Local machine owners can modify
their own database/code; institutional tamper resistance remains outside scope.
Sections 3 and 4 remain planned until this checkpoint is accepted.
