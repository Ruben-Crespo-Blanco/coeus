# Round 02 implementation and manual validation

This record is separate from the accepted first round. Feature decisions are in
[the Round 02 review](features-for-review.md). User acceptance of Round 01 does not
mark new Round 02 changes as manually validated.

| Group | Approved scope | Status |
| --- | --- | --- |
| 1 | UI01 pane sizing/order, UI02 presets/focus, UI03 course navigation, UI04 library organization | Implemented 10 December 2026; done; user accepted 12 December 2026 |
| 2 | UI06-UI07 and UI09-UI10: reading, writing, discussion and references | Implemented 12 December 2026; automated and isolated-browser checks passed; user accepted 12 December 2026 |
| 3 | UI11-UI14: test interface, feedback, settings and reading comfort | Implemented 12 December 2026; automated and isolated-browser checks passed; user accepted 12 December 2026 |

UI05 remains deferred. UI08 remains rejected; no conflict-comparison UI was added.
Strict mastery progression, assessment requirements and test isolation remain core
requirements. None of these presentation controls grants access to locked content.

Acceptance: **all three groups are done and user-accepted on 12 December 2026**.
Checklist ticks record user sign-off; see the [acceptance record](../acceptance-2026-12-12.md)
for scope and verification boundaries.

## Group 1 manual validation

Reload the app after restarting the server if needed; refresh cached static files
if the new controls do not appear. No database migration or provider setup change
is needed. No paid provider calls were made during implementation checks.

- [x] **UI01 - Resize:** open material and teacher. Drag their divider, then Tab
  to it and try Left/Right arrows, Home and End. Try Narrower/Wider under each
  pane's Arrange pane menu. Open the other panes and resize again. Neighbouring
  panes must stay readable, with a 300 CSS-pixel minimum in multi-column rows.
  Narrow screens stack panes at full available width instead of overflowing.
- [x] **UI01 - Order:** drag a pane title onto another pane, then make the same
  change with Move earlier/Move later. Check reading and keyboard order follow
  the displayed order. Existing notes and source references should remain usable.
  Reordering text, charts or PDF contents is not a drag handle.
- [x] **Per-course restoration:** resize/reorder, refresh and reopen the same
  course. Verify the layout returns. Change a second course's arrangement and
  return to the first: its saved arrangement should remain independent. Preferences
  belong to this browser/device, not the learning archive.
- [x] **UI02 - Presets:** try Reading, Read and discuss, Read and write, and Source
  comparison. Closed panes must leave the available space to the remaining panes.
  Save my layout, change the arrangement, then use My layout. Reset layout should
  restore the default arrangement without erasing the personal preset or notes.
- [x] **UI02 - Focus:** use Focus pane, then Restore workspace. The prior open
  panes, order and widths must return. Secondary dashboard/history/task/review
  panels are temporarily hidden rather than discarded. Generation keeps running.
  Confirm typing, reading position and original-PDF browsing remain usable. Try
  selecting a different pane from the toolbar while focused.
- [x] **UI03 - Outline:** filter a large course by chapter, unit and lesson titles.
  Only matching branches open, and Clear filter restores the saved expansion.
  Expand all, Collapse all, and Jump to current lesson should work. Collapse a
  branch, scroll the sidebar, refresh and check both states return per course.
- [x] **UI03 - Location and progression:** use the course/chapter/unit breadcrumb
  and Previous lesson/Next lesson. Breadcrumb chapter/unit controls jump to the
  current branch. A locked Next is disabled and explains the preceding-test
  requirement. Filtering may reveal a locked title/status but never its teaching,
  assessment, source preview or an actionable lesson link. Test existing gates.
- [x] **UI04 - Library:** with several courses, try title search and each sort
  order. Pin an older course, refresh, then unpin it. Pins appear above unpinned
  results. Last opened reflects openings on this device. A filter that excludes
  the active course must keep it and its outline visible, with an explicit label.
  Clear filter and no-results states should be understandable.
- [x] **Existing-course continuation regression:** open an existing course and use
  Continue learning. Repeat after pinning/filtering courses or after a background
  task refreshes the library. The outline must remain usable, the next lesson must
  open, and due recall must retain its recall action. Close course material and
  Continue again: it should reopen that pane. Stored progress and gates must remain.
- [x] **Test restrictions:** start an ordinary or evaluation test from a study
  layout or focus view. The layout controls, navigation, library and all study
  panes must be unavailable. Finish/leave the test and confirm the normal layout
  returns. Presets, personal layouts and divider controls must not bypass the test.
- [x] **Accessibility and rendering:** verify pointer, keyboard and touch at wide
  and narrow sizes, light/dark themes and zoom. Check divider names/values, button
  labels, focus return, drag alternatives, native PDF behavior, and assistive
  reading order after reordering. Record browser/viewport/assistive technology
  and any issues here when validating the group.

## Implementation and verification boundaries

`layout.js` manages validated device-local weights/order, responsive measured rows,
dividers, personal/preset layouts and temporary focus. It avoids moving pane nodes
when only visibility or widths change; when supported, the browser's state-preserving
move operation is used for reordering. Otherwise ordinary DOM moves are used: native
Native PDF viewer behavior was left to user validation, now signed off. UI10 adds navigation history through Coeus controls; native viewer scroll tracking remains outside scope. Focus view is temporary and exits before test isolation is applied.

`navigation.js` manages title filtering, breadcrumbs/neighbours, expansion/scroll
preferences and library metadata using existing course/progress APIs. No additional
lesson generation, assessment mutation, provider calls or changes to backend access
rules are introduced. A personal layout changes presentation only.

Layout/pins/recency/navigation preferences are browser-local and contain metadata,
not API keys or lesson text. Clearing browser storage resets them. When storage is
unavailable, controls still work for the session. Existing notebook recovery remains
as implemented in Round 01. No schema or archive format changes are needed.

Verification: 132 backend tests and 42 JavaScript tests, plus lint, formatting,
syntax and documentation-link checks. The JavaScript harness checks allocation,
restoration, pointer/keyboard control logic, focus/test isolation, locked navigation,
and library behavior; it does not establish actual browser/PDF/screen-reader output.
The original Group 1 browser-tool limitation was subsequently resolved for the Group 2 and Group 3 isolated checks below.
The checklist above is signed off by the user on 12 December 2026.


### Navigation regression correction

A connected-DOM regression in the new library renderer was corrected on 10 December
2026. Replacing course wrappers could detach the outline, making subsequent ID
lookups fail during course initialization. The outline is now preserved in a stable
connected container during list rebuilds. Tests explicitly model ID lookup failure
for detached outline nodes, which the generic frontend harness had previously
masked. Read-only inspection confirmed existing plans match their stored lesson
sequences; no course/progress repair or migration was needed. Hard-refresh static
assets if the browser still uses the earlier JavaScript.


## Group 2 — reading, notes, discussion and references

Implemented 12 December 2026. Agent browser checks completed before starting Group 3;
user acceptance recorded on 12 December 2026.

- **UI06:** select text within an app-rendered lesson passage or source excerpt and
  use Selected passage actions. Ordinary passage buttons offer the same operations
  without selecting text. Ask prepares an editable question alongside any existing
  draft; only Send requests a tutor reply. Quote adds text, source/page labels and
  a return link to the shared course notebook. These actions are unavailable in tests.
- **UI07:** the notebook provides heading/list/emphasis/link/code controls, safe
  Markdown preview, heading navigation and find next/previous. Editor position is
  remembered per course/device. Existing autosave, Save now, draft recovery and
  stale-write safeguards remain. Native formatting/quotation insertion supports
  undo in the checked browser; unsupported browsers use a plain-text fallback.
- **UI09:** discussions initially render 40 messages, with older messages in groups
  of 40. Search covers all saved messages and reveals older matches. Jump to latest,
  a new-reply indicator and Copy response support deliberate navigation. Copy uses
  visible response text. Incoming replies retain the reader's place when they have
  moved away from the latest message. Existing bookmark links remain usable.
- **UI10:** the reference pane offers previous/next original page, recent pages and
  Back to previous reference. A bounded history is stored per course on this device.
  Citation buttons preview quotation text on hover/focus; opening evidence gives a
  persistent equivalent. Source authorization remains enforced by existing APIs.

### Group 2 manual checklist

- [x] Select a paragraph, prepare a question, edit it and send it deliberately.
  Repeat with the ordinary passage button and with an app-rendered source excerpt.
  Existing unsent thoughts must remain; preparing a draft must not request a reply.
- [x] Quote a passage into existing notes. Check its source/page and return link.
  Format notes, undo/redo, preview code/links, jump to a heading and find next/previous.
  Switch lessons and refresh; notes and the editor position should remain.
- [x] Search an explanation older than 40 messages. Show older groups, copy an
  answer, read earlier messages while a new reply arrives, then Jump to latest.
- [x] With a retained multi-page source, navigate A → B → Back to A. Refresh and
  reopen the remembered reference. Compare original page numbers and PDF identity.
  Check quotation previews with mouse, keyboard and persistent evidence on touch.
- [x] Start a test with these panes/actions open; all study content must be hidden
  and unavailable until finishing or leaving. Verify locked lessons remain locked.

`passages.js`, `conversation.js`, the existing notebook/reference modules and the
safe renderer own these controls. Course notes stay in the local backend. Reference
history and editor-position preferences contain device-local metadata; selections
and copied responses do not enter any new model prompt or remote service.

Agent checks used a separate synthetic Mechanics course with 90 saved messages.
Browser verification covered passage-to-draft without sending, cited notebook
quotation, formatting undo, safe preview, note search, save/refresh recovery,
older-message search, response copying, source evidence/recent-page state and test
isolation. A browser check caught and corrected formatting insertion while the
workspace was inert; quotation insertion was also rechecked with native undo.
Automated checks additionally cover incoming-message scroll preservation and
multi-page PDF-reference history. The browser fixture had a single-page source;
retained multi-page native PDF viewer behavior and touch/screen-reader output still
were outside the agent browser check; user sign-off is recorded above. Native PDF text selection is not part of passage actions.

## Group 3 — tests, activity, settings and reading comfort

Implemented 12 December 2026. Agent browser walkthrough complete; user acceptance recorded on 12 December 2026.

- **UI11:** numbered question navigation identifies Answered, Unanswered and Flagged
  using learner interaction only. Jump to next unanswered moves focus to the
  question. Review my answers opens a summary and offers Return to test or Submit
  my answers. Submission stays blocked while any question is unanswered, matching
  existing rules. Flags recover alongside choices/reasoning in the existing draft
  JSON; their IDs must belong to that issued attempt. Flags never reach grading.
- **UI12:** the top-bar Activity inbox records bounded, dismissible local completion
  and attention notices. Opening a notice reveals its specific task, including
  dismissed/minimized tasks. Stage text uses real task state. Paused/retrying tasks
  explain retained work, show existing explicit recovery/cancel actions and offer
  a copyable diagnostic reference. Technical traces remain in Development diagnostics.
  Existing scheduled generation recovery is unchanged; inbox actions introduce no
  retry, API call, browser permission request or billing behavior by themselves.
- **UI13:** Connection, Appearance, Usage and Local data are separate settings
  sections. A compact provider/model summary remains in the top bar. Unsaved fields,
  saved-key status and dated connection-check results are distinct. Custom model
  and endpoint guidance stays inline. Connection checks remain explicit and billable;
  their local date is a past observation, not a current quota/quality guarantee.
- **UI14:** line spacing and text measure join existing appearance controls, with a
  reading preview and a reading-only reset. Expand visual inspects the saved diagram,
  chart, simulation or source-page image at 100/150/200%, keeping captions, alternatives,
  source links and existing interactive controls. Close restores focus and reading
  position. Following a visual citation closes inspection and opens source evidence.

### Group 3 manual checklist

- [x] On a longer issued test, navigate answered/unanswered questions, flag several,
  add reasoning, refresh and check recovery. Use next unanswered, review, return,
  change an answer and submit. No correctness or hint may appear before grading.
- [x] Complete or interrupt a generation task while reading. Activity must gain a
  notice without opening panes or moving the reader. Open the relevant task, copy
  its diagnostic reference, minimize/dismiss it and dismiss the inbox notice.
  Cancel explicitly and check no future automatic attempt is advertised for it.
- [x] Open each settings section. Identify the selected model, type a change and
  check unsaved/saved feedback. Distinguish a saved key from an explicitly checked
  connection and its date. Check a provider failure is visible. Secrets stay masked.
- [x] Change line spacing/measure and preview/reset reading preferences. Refresh
  and verify persistence. Expand each kind of saved visual, zoom, use its existing
  controls/source links, close with the button or Escape, and check focus/scroll.
- [x] Repeat at narrow widths, dark theme and keyboard-only input. Enter a test
  from an open visual: it and every study pane must be unavailable during the test.

`test-interface.js`, `activity.js`, `settings.js` and `reading.js` manage presentation.
Recovery stores flags in existing draft JSON; there is no SQLite schema migration
or assessment policy change. Bounded inbox/history/appearance/check-date metadata
belongs to this browser/device. Credentials are excluded from that metadata.

Agent browser checks covered a recovered flagged/answered question with reasoning,
blocked incomplete submission, next-unanswered focus, deliberate final submission
and existing colored feedback; an explicit synthetic connection check; grouped local
data/appearance settings; spacing/measure preview; saved-diagram zoom, captions,
focus return and citation navigation; inbox/task links, diagnostic copying and
explicit cancellation/dismissal. A synthetic visual-provider failure preserved the
saved illustration and exposed scheduled recovery through task details. Cancelled
work no longer advertises a scheduled retry. Browser console showed no errors on
the final checked flow. The browser was approximately 782 × 782 CSS pixels; other
sizes, source-image/chart zoom, real providers/quotas and assistive technology still
were outside the agent browser check; user sign-off is recorded above. No real credentials, learner records or paid APIs were used.

Final regression verification: **172 backend tests**, **69 frontend checks**, Python
lint/formatting and JavaScript syntax checks passed. The added coverage exercises
flag recovery/validation, explicit review submission, quiet/dismissible task links,
settings/readability state, safe Markdown, source history, passage drafts and
conversation browsing. Disposable verification data/server were removed afterward.
