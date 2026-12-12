# Prepared learning and a single Begin test action

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Implemented: 12 December 2026. Done and user-accepted on 12 December 2026.
This is an explicitly requested follow-up to the assessment workflow, separate
from the previously accepted core feature sections and UI review groups.

## Learner flow

The current lesson title and **Begin test** stay above the adjustable/collapsible
central panes. The control remains available when the material pane is closed or
while writing notes. It is disabled until the lesson exists and hidden during an
active test with the other study controls.

Begin test consumes a matching ready, unattempted preparation immediately. It needs
no model call or credentials when that preparation already exists. If preparation is
needed, the same action queues/reuses a durable job and opens the test automatically
when ready. The learner can continue studying. The pending start is persisted locally
for the same course/lesson and survives refresh. **Keep studying** withdraws only the
automatic opening, retaining background work. Preloading alone never starts a test.

**Prepared tests & material** lists saved tests as ready, preparing/waiting,
submitted, left or needing preparation, and shows generated/preparing/unavailable
lessons by chapter. The inventory reads private saved preparation records, not a
limited window of recent jobs. Older unissued tests remain usable even when the
original task record is absent. Answer keys and future teaching are not exposed.
Explicitly selecting a ready saved test uses that preparation. An active attempt
remains the same attempt across repeated Begin requests and refresh.

## Preparation ahead

Opening a lesson schedules the current lesson's fresh test, remaining material in
its chapter, that chapter's cumulative test, and the next chapter's material. The
window stops there; it does not generate the entire course. Preparing the chapter
review waits for its lesson banks to exist, but does not wait for the learner to
open or pass every lesson. The normal pass/introduction gates still control issuance.

Requested tasks run before queued background work; current tests and chapter review
preparation run before next-chapter material. Already prepared material/forms are
reused. The buffer keeps one unused test per scope; after an attempt is issued, the
next requested/preload cycle may prepare a new unseen form. Explicit cancellation
is respected across later preload completions and repeated scheduling.

Future material is generated privately using a trusted internal preparation path.
It remains unintroduced and locked. Public lesson, tutor, test and study APIs retain
prerequisite gates. Merely generating a future lesson grants no progress or mastery.
Opening a prepared lesson after unlocking marks it introduced and reuses its content.
Reports and retirement still invalidate defective prepared items without waiving
coverage or allowing old seen items into a scored attempt.

During a test, queued generation stays paused. An existing provider request may
finish and record its usage, then generation pauses before publishing/starting more
work. Leaving/submitting resumes it. It is not discarded merely to enter a ready
test. New study/inventory requests remain blocked during the attempt. User Cancel
and shutdown still follow the existing cancellation/restart recovery policy.

Preloading uses the selected provider and may incur charges. Existing token/spend
limits, unknown-usage guards and recovery backoff apply to every generated stage.
No alternate model/provider is silently chosen. Failed background connection setup
does not prevent reading a saved lesson. Generation tasks remain minimized by default.

## Manual validation

- [x] Restart the backend and refresh. Reopen a course with an old ready but untried
  test. Confirm it appears under Prepared tests & material and Begin test opens it
  without generating a replacement.
- [x] Close the material and tutor panes; open the notebook. Confirm the current
  title and Begin test remain visible above the pane workspace.
- [x] Request a test with no ready form. Continue reading while it is prepared;
  confirm the test opens without a second click and study panes become unavailable.
- [x] Refresh while waiting. Confirm the requested test still opens when ready.
  Select Keep studying during another wait and confirm it no longer opens automatically.
- [x] Leave/submit, then take another scored attempt. Confirm its questions have not
  been exposed in an earlier attempt; old questions remain available for neutral practice.
- [x] Open a lesson and inspect the material inventory. Confirm its test and chapter
  review become prepared, and next-chapter lessons are generated privately.
- [x] Try opening a prepared locked lesson, chatting about it or taking its test.
  Confirm access remains blocked until prerequisites pass. After passing, opening
  it should reuse the existing content and record introduction.
- [x] Start a ready test while background work is in flight. Confirm entry does not
  wait for unrelated generation, panes are isolated, and work resumes after the test.
- [x] Cancel a background test. Let other preloads finish and reopen the same lesson;
  confirm cancellation is not silently undone. Explicit Begin can request it again.
- [x] Confirm next-chapter preparation respects configured usage/spending limits
  and does not continue through further chapters.

Automated verification uses synthetic providers, with no paid calls. It covers
saved inventory without task history, one-action issuance, prefetch bounds, locked
material/introduction, reuse, offline ready-test entry, in-flight checkpointing,
cancellation and chapter-test priority, plus UI intent restoration and pane isolation.


Verification record: the full backend suite passed with 170 tests; 56 frontend
checks passed. The 11-test prepared-learning suite also passed after inventory
status refinements. Lint, formatting, syntax and whitespace checks passed. Read-only
inspection confirmed existing unattempted preparations can be reused. No paid calls
were made. User acceptance recorded on 12 December 2026; the agent made no live-provider checks.
