# First-use workflow audit

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Assessed and corrected: 12 December 2026. Status: all nine findings implemented;
automated and isolated-browser verification passed. User acceptance recorded on 12 December 2026.

Four reproducible bugs and five usability findings emerged from the original
browser walkthrough. The observations below are retained as a historical record;
the resolution table describes the implemented corrections. The ordinary learning
path continues to support one-action tests, refresh recovery and progression.

## Method and limits

- Ran the current working tree in an isolated local profile, starting with no
  courses, model selection or credentials. Used a synthetic mechanics PDF, two
  lessons, deterministic model responses and an in-memory credential store.
- Used the actual browser interface for setup, import, lessons, tutoring, notes,
  sources, tests, practice, history, completion and backup export/preview. Browser
  observations were corroborated against the responsible source functions.
- Browser viewport was approximately 782 by 782 CSS pixels. The overlap finding
  is confirmed at that size; other sizes and mobile devices were not independently
  assessed. The viewport was not artificially changed for screenshots.
- Traced the archive validator and compared an unchanged export with an in-memory
  copy that excluded only the unsupported task kinds. No learner library was
  replaced. No actual learner records, OS credentials or API credits were used.
- This does not assess live model accuracy, generated illustration quality,
  provider quotas, external research quality or real spending enforcement. Model
  calls were synthetic, external research disabled, and usage controls were
  inspected rather than validated against a billable service.
- The original assessment did not change production code. The subsequent fixes
  use the existing testing tools; no new checking framework or dependency was added.

Priorities: **P1** blocks an important learning/recovery operation; **P2** disrupts
normal use; **P3** adds confusion or unnecessary work. These are product priorities,
not security classifications. Recommendations preserve strict mastery gates,
fresh tests and default preparation ahead.

## Findings at a glance

| ID | Priority | Kind | Learner-visible problem |
| --- | --- | --- | --- |
| A01 | P1 | Bug | The app rejects its own backup after normal test/prefetch activity. |
| A02 | P1 | Bug | Newly generated remediation hides the test feedback just shown. |
| A03 | P2 | Bug | The sticky test toolbar covers the beginning of a lesson. |
| A04 | P2 | Bug | Refreshing a practice test can leave the lesson and URL disagreeing. |
| A05 | P2 | Usability | First-time import reaches a technical model-setup error without guided recovery. |
| A06 | P2 | Usability | Successful course creation leaves the first-course welcome screen unchanged. |
| A07 | P2 | Usability | The test screen does not identify its course, lesson/unit or scope. |
| A08 | P3 | Usability | Completion offers Continue learning without a clear next review date. |
| A09 | P3 | Usability | Open history can stay stale, and its labels expose internal terminology. |

## Resolution and verification

The user requested correction of all findings after the audit. All nine are now
implemented, preserving mastery gates, fresh questions, private preparation ahead
and minimized generation tasks.

| Finding | Implemented correction | Verification |
| --- | --- | --- |
| A01 | Archive validation uses the supported task-kind definition, including exam and lesson prefetch. | Regression exports, previews and restores a library containing both kinds, then issues its saved test without another model call. The same browser export/preview path now succeeds. |
| A02 | Lesson refresh has an explicit background mode. Submission refreshes current teaching and queues remediation while retaining the result; later checked content preserves feedback, history, focus and reading position. | Regression covers ordinary and resumed tests with delayed completion. Browser verification left the 50% feedback visible after new remedial content appeared. |
| A03 | Root scroll padding follows the actual sticky-toolbar height, including wrapping/resizing; the prepared-material list has its own bounded scroll area. | At 782 by 782 CSS pixels, the toolbar bottom was approximately 185 pixels and the first passage began at 306 pixels, fully below it. A browser screenshot confirmed visible lesson text. |
| A04 | Concept tests use the tested lesson's canonical address and return to that same lesson. Cumulative tests retain a matching current-course lesson where available. | Refreshed cross-lesson practice returned to Forces with the Forces URL, rather than retaining the Acceleration URL. |
| A05 | Import shows connection readiness, an inline error and a Configure model action. Settings return focus to the intact import and clear resolved setup errors. | Browser setup began without a model, retained the selected PDF/goal, and continued after setup; regression checks no billed connection probe occurs before readiness. |
| A06 | A finished import displays Course ready and Start learning beside the form and updates the welcome state. The action opens the next lesson directly. | Browser verification opened Forces from Start learning while Generation tasks remained minimized; regression also checks the destination. |
| A07 | Active/resumed tests receive title-only context and show course, chapter/unit/lesson and test purpose. | Browser lesson/practice headers showed the correct hierarchy and purpose. API regression checks metadata survives active-test recovery without revealing answer keys. |
| A08 | Completion offers Revisit lessons, shows the nearest existing recall date and avoids the alert dead end. Empty review queues show that date too. | Backend completion/review responses agree on the date. Browser verification showed the next day's recall and revisiting opened the outline without an alert. |
| A09 | An open history refreshes after submission. Entries identify their course/scope and use Lesson mastery check, Practice only, Recall check or Learning evaluation. | Browser history gained the latest attempt while remaining open. Regression checks refreshed entries and the distinction between scored and neutral practice. |

Verification: **171 backend tests**, **62 frontend checks**, Python lint/formatting,
JavaScript syntax and whitespace checks passed. Browser checks used deterministic
responses, a separate local profile and an in-memory credential store; no real
learner records or paid APIs were used. The disposable server/profile and synthetic
download were removed afterward. No SQLite/archive format migration was needed.

The original findings follow, with reproduction steps useful for manual acceptance.

## A01 — Exported backups containing new task kinds cannot be previewed for restore

**Reproduction:** Create a course, open a lesson and let default preparation run.
Take a test. Open Backups & Trash, download a learning archive, select that exact
file and click Preview restore.

**Observed:** The preview reports that the archive is corrupt, unsupported or
failed integrity validation. This happened with a freshly exported, unmodified
archive. The replace-library step was never reached or performed.

**Cause:** [archives.py](../../backend/archives.py), `decode_archive`, validates job
kinds against an older list. It accepts course, lesson, tutor, quality, review,
visuals and evaluation, but rejects the now-normal `exam` and `lesson_prefetch`
records. The export includes these records.

**Corroboration:** Exception tracing identified `ValueError: Invalid job
configuration`. The original export was rejected. An in-memory copy excluding
only `exam` and `lesson_prefetch` job rows, with its checksum recomputed, passed
the same decoder. The actual database was unchanged.

**Impact:** A learner can believe their backup is usable and discover the problem
only when trying to recover. The exported bytes are not proven lost or corrupt;
the current importer refuses valid application-generated state.

**Recommendation:** Accept the supported task kinds while retaining strict
configuration validation. Keep the supported-kind definition consistent with the
registered tasks. Recheck an export containing both kinds through preview and
restore in a disposable profile.

## A02 — Background remediation makes failed-test feedback disappear

**Reproduction:** Open a lesson, take its first scored test and fail at least one
question. After submission, allow the newly requested remedial lesson to finish.

**Observed:** The failed test was saved at 50%, the outline changed to Practice
needed and remedial content appeared. The result/answer-feedback panel was then
hidden. The learner had to reopen Test history to recover the result.

**Cause:** The submit handler in [app.js](../../backend/static/app.js) renders the
result and reopens the lesson. If remediation still needs generation,
`queueLesson` leaves `lessonWaiting` set. Its eventual completion in
[recovery.js](../../backend/static/recovery.js), `updateJobView`, calls `openLesson`
again. `displayLesson` calls `hidePanels`, which includes `result-panel`.

**Impact:** The learner loses the feedback needed to understand their mistakes
precisely when the system is asking them to work through those mistakes. The
stored result itself remains available; this is a display/state bug.

**Recommendation:** Refresh remedial lesson content without dismissing the active
result or moving the learner's reading position. Dismiss feedback only through an
explicit learner action or navigation. Verify with a delayed remedial response,
not only a result rendered synchronously.

## A03 — Automatic scrolling places lesson text underneath the sticky toolbar

**Reproduction:** From a new course, select Continue learning and wait for its
first lesson to appear. Leave the default panes open.

**Observed:** At the assessed viewport, the title/test toolbar occupied roughly
the first 185 vertical pixels. The first lesson section began around pixel 109,
underneath it; its heading/text were obscured. The reading pane itself had not
been scrolled internally. A learner had to adjust page scrolling to see the start.

**Cause:** [style.css](../../backend/static/style.css) makes `assessment-toolbar`
sticky at `top: 0`. [workspace.js](../../backend/static/workspace.js), `scrollTo`,
uses `scrollIntoView` with `block: start` without compensating for that toolbar.
`displayLesson` uses this operation when opening the lesson.

**Recommendation:** Reserve the toolbar's actual height when scrolling/focusing
reading targets. Keep the title and Begin test visible while ensuring they do not
cover the material. Check the same behavior when the prepared-material disclosure
changes the toolbar height.

## A04 — A resumed practice test changes lesson state without changing the URL

**Reproduction:** Unlock a second lesson. While viewing Acceleration, open the
practice bank and choose Practice this lesson for the earlier Forces lesson.
Refresh during the practice test, then submit it.

**Observed:** The browser URL still identified Acceleration, but the current
lesson heading and material identified Forces. Refreshing or bookmarking that
address therefore does not consistently return to what the learner was viewing.

**Cause:** The active-test startup path in [app.js](../../backend/static/app.js)
sets `state.concept` from the attempt's concept scope, irrespective of the current
route. After submission it opens that concept without reconciling the URL or
retaining the learner's originating lesson separately.

**Recommendation:** Choose an explicit return context for cross-lesson practice
and preserve it through refresh, or navigate to the tested lesson's canonical
address. Keep the displayed lesson, browser URL and saved resume target aligned.

## A05 — First use needs a model-setup handoff before import

**Reproduction:** In a clean profile, use Create your first course, select and
preview a valid PDF, enter a goal and click Build my course without first visiting
the settings wheel.

**Observed:** The import was allowed as far as the connection check, which showed
`Set an AI model in the UI or COEUS_MODEL` and a request reference. There was no
direct setup action beside the import button. With the long sidebar form scrolled
to its submit button, the error in the main workspace could be offscreen.

**Recommendation:** Show connection readiness in the import flow and offer a
direct Configure model action that returns to the intact import. Keep errors
beside the action that failed and describe the next step in learner language.
Keep the settings wheel as the normal home for model configuration.

## A06 — Course generation finishes without updating the welcome state

**Reproduction:** Build the first course and remain on the home screen until the
background task completes.

**Observed:** The library gained Mechanics and the saved-course count became one,
but the main area still offered Create your first course. The import form still
said Ready to generate. The successful task's Open course link was inside its
collapsed details, in the generation panel that correctly starts minimized.

**Recommendation:** Keep tasks minimized by default, but show Course ready and
Start learning beside the import or in the welcome area. Update the empty-state
copy when the first course exists. No extra task-panel expansion should be needed.

## A07 — Test screens lose their learning context

**Observed in lesson, practice and unit tests:** Once study panes/sidebar are
hidden, the heading is A moment to think for yourself. Instructions explain
scoring and practice status, but do not name the course or tested lesson/unit.
This is especially confusing when returning to an active test or starting
practice for an earlier lesson.

**Source:** [app.js](../../backend/static/app.js), `renderExam`.

**Recommendation:** Add a compact, persistent context line such as
Mechanics / Foundations / Motion — Unit test, and distinguish mastery checks,
neutral practice and evaluation. Do not expose study content or weaken test
isolation.

## A08 — Completion does not explain when to return

**Reproduction:** Pass every lesson while none is due for recall. Open Review
queue, then use Continue learning.

**Observed:** The queue says No review is due and the dashboard says All lessons
passed. Continue learning remains available and opens an alert saying to revisit
lessons or return for due recall. Those next-step surfaces do not give the date
of the next already-scheduled review.

**Recommendation:** Replace the dead-end action with a clear completed-for-now
state, the nearest existing recall date and options to revisit/practice. This is
guidance from existing review data, not a calendar or scheduling feature.

## A09 — History is hard to interpret and can look out of date

**Reproduction:** Open Test history after a failed test, then take and pass another
test without leaving the page.

**Observed:** The previously opened history still showed the earlier 50% entry
while the new result showed 100%. Reopening history fetched the latest data. Its
entry labels included `concept / practice`, although that attempt was a scored
mastery check; the separate practice bank is deliberately neutral.

**Source:** [app.js](../../backend/static/app.js), the submit and history handlers.
History is fetched only when its button is clicked and the labels use API values.

**Recommendation:** Refresh an open history after submission or visibly mark it
as needing refresh. Use learner-facing labels such as Lesson mastery check and
Practice only while preserving the existing API purpose values.

## Checks that worked in the walkthrough

| Journey | Observation |
| --- | --- |
| First PDF import | File preview showed page/text counts before model generation. A configured synthetic connection allowed course creation. |
| Lesson access | The first lesson opened from Continue learning. The second stayed locked until the first scored check passed. |
| Preparation ahead | Future material and a chapter form were prepared without introducing/unlocking the future lesson. |
| Ready test | Begin test opened an existing ready form with one action. |
| Test not yet prepared | One Unit test click queued generation and opened the four-question test automatically when ready; no second Start action was needed. |
| Test boundary | Study panes and settings were unavailable during the attempt. |
| Test completion safeguards | Submitting with an unanswered question was blocked with a useful message. |
| Interrupted test | Refresh restored selected choices and written reasoning. |
| Fresh retry | The second scored form used different scenarios from the first observed form. |
| Progression | Passing the first lesson unlocked Acceleration; Continue learning opened it. Passing both updated completion to two of two. |
| Tutor | A submitted message and checked response appeared in the saved transcript. |
| Course notebook | Notes saved, survived a test/refresh and remained available in the next lesson. |
| Historical practice | Previously seen questions were available through a clearly neutral practice flow; practice completion stated that mastery and intervals were unchanged. |
| Sources | Citation text was available without a retained PDF. Attaching the matching synthetic original succeeded and exposed the embedded-PDF viewer controls. |
| Settings | Saved-connection status and usage/limit controls were accessible. No conclusion about real token accounting is drawn from synthetic responses. |
| Library backup | Export downloaded; preview safely rejected the unsupported state without replacing the current library. See A01 for the failure. |

## Original correction order

1. A01: make ordinary learning archives recoverable.
2. A02: preserve failed-test feedback during background remediation.
3. A03 and A04: fix reading visibility and navigation consistency.
4. A05 and A06: guide first setup and hand off a finished course into learning.
5. A07–A09: improve test context, completion guidance and history clarity.

These corrections were explicitly requested after the audit and have been
implemented. Live-provider/visual-quality checks, a browser-driven destructive
restore/purge and a cross-browser/mobile sweep remain outside the verified
coverage. Archive restoration was verified through the API in a disposable profile.
