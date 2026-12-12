# Round 02: user interface and quality-of-life proposals

Prepared and reviewed: 10 December 2026. **Status: user decisions recorded;
12 accepted, UI05 deferred, UI08 rejected as unclear. All three groups are done and user-accepted on 12 December 2026; Groups 2–3 also passed automated and isolated-browser checks.**

Accepted: UI01-UI04, UI06-UI07, UI09-UI14. UI05 (command palette/shortcuts) is
outside the current implementation scope. UI08 (notebook conflict comparison)
is rejected because the proposal was unclear; its description is retained only
as decision history. Existing stale-write protection and recovery remain intact.

This round builds on the [accepted first round](../round-01-core-learning/implementation-sections.md).
It concerns how learners navigate, read, write and manage their workspace. It does
not add learning algorithms, assessment policies, content generation services,
accounts, subscriptions, schedules or gamification.

**Fixed requirement:** strict prerequisite progression remains a core feature.
No proposal permits skipping a mastery gate, makes gating optional, changes test
requirements, or exposes study material during a test. Locked topics remain locked
through every shortcut, search result, preview, saved layout and deep link.

The current app already has four adaptive panes, autosaved course notes, search,
bookmarks, source references, task controls, appearance settings and recovery.
The proposals below refine those capabilities rather than propose them again.
Small changes to preference/metadata persistence may be needed; their purpose
remains UI convenience. No automatic additional model calls are proposed.

## Review list

Decisions below reflect the user's review. Future changes can be recorded by ID
with **Accept**, **Reject**, **Defer**, or **Revise**, optionally adding a comment. IDs use UI rather than F to keep these decisions separate from Round 01.
P1 means first candidates for this UI round; P2 means useful later refinements.
S/M/L are relative implementation effort, not delivery estimates.

| ID | Priority | Effort | Proposal | Decision |
| --- | --- | --- | --- | --- |
| UI01 | P1 | M | Resize and reorder open panes | Done — user accepted 12 December 2026 |
| UI02 | P1 | M | Workspace presets and temporary focus view | Done — user accepted 12 December 2026 |
| UI03 | P1 | M | Faster course-outline navigation | Done — user accepted 12 December 2026 |
| UI04 | P1 | S | Find, sort and pin courses in the library | Done — user accepted 12 December 2026 |
| UI05 | P2 | M | Command palette and discoverable keyboard shortcuts | Deferred |
| UI06 | P1 | M | Act on selected passages without copying between panes | Done — user accepted 12 December 2026 |
| UI07 | P1 | M | Practical notebook editing tools | Done — user accepted 12 December 2026 |
| UI08 | P1 | M | Compare and resolve conflicting notebook edits | Rejected - unclear |
| UI09 | P1 | M | Easier navigation through long teacher conversations | Done — user accepted 12 December 2026 |
| UI10 | P1 | M | Source-reference navigation history | Done — user accepted 12 December 2026 |
| UI11 | P1 | M | A clearer test-taking interface | Done — user accepted 12 December 2026 |
| UI12 | P1 | M | Quiet notifications and actionable task errors | Done — user accepted 12 December 2026 |
| UI13 | P2 | M | Clearer settings and connection state | Done — user accepted 12 December 2026 |
| UI14 | P2 | M | Reading comfort and visual inspection controls | Done — user accepted 12 December 2026 |

## UI01 - Resize and reorder open panes

**Problem:** the grid shares space automatically, but learners cannot choose the
order or give a difficult source page more room than the discussion.

**First version:** draggable width dividers and pane-order controls, with keyboard
and button alternatives. Remember preferences on this device for each course.
Provide Reset layout and minimum readable widths; narrow layouts keep an explicit
pane order rather than squeezing columns.

**Acceptance:** widen the PDF pane, move the notebook beside it, close the teacher,
and refresh. The remaining panes occupy the available space and the chosen order
returns. Keyboard users can make the same changes. No floating desktop windows.

## UI02 - Workspace presets and temporary focus view

**Problem:** changing between reading, discussion and note-taking takes several
pane toggles and can disturb a useful arrangement.

**First version:** built-in Reading, Read and discuss, Read and write, and Source
comparison layouts, plus one saved personal layout per course. Temporarily maximize
any pane with an obvious Restore workspace action. Hide secondary utility panels
in focus view without deleting their state or stopping generation.

**Acceptance:** focus the notebook, return, and recover the same open panes and
widths. Presets affect presentation only. Test mode overrides every preset.

## UI03 - Faster course-outline navigation

**Problem:** long courses make the current location and nearby unlocked lessons
harder to find, even with the existing collapsible sidebar.

**First version:** a filter within the outline, Jump to current lesson, expand/
collapse controls, and a compact course/chapter/unit breadcrumb. Previous and Next
actions follow the existing sequence; a locked Next explains the prerequisite.
Remember outline expansion and sidebar position per course.

**Acceptance:** find and revisit an unlocked lesson in a large course, then jump
back to the current lesson without manually reopening every branch. Filtering
reveals titles and access status, never locked teaching or assessment content.

## UI04 - Find, sort and pin courses in the library

**Problem:** an accumulating library becomes a long list competing with the active
course outline for sidebar space.

**First version:** title search, Recently opened/Alphabetical/Recently created
sorting, and pinned courses above the rest. Display compact last-opened information
and preserve the active course while filtering. Offer Clear filter and no-results
states. Pins and sorting are personal navigation preferences.

**Acceptance:** locate an older course in a library of twenty courses, pin it,
refresh, and find it again. Generated course structure/titles, Trash, mastery and
the learning sequence remain unchanged.

## UI05 - Command palette and discoverable keyboard shortcuts

**Decision:** deferred by the user; excluded from current implementation.

**Problem:** recurring actions require moving between the toolbar, sidebar and gear.

**First version:** a searchable action palette for opening panes, switching to an
unlocked lesson, searching the course, opening settings, and focusing the notebook.
A shortcut help sheet lists bindings; commands also remain available through
ordinary controls. Avoid browser/OS conflicts and single-letter bindings while
typing. Commands that could spend API credits still require an explicit action.

**Acceptance:** perform ordinary navigation without a mouse. During tests, the
palette cannot open study panes or source material; only permitted test actions
are exposed. No new assessment bypass or automatic generation.

## UI06 - Act on selected passages without copying between panes

**Problem:** asking about a sentence or collecting a quotation takes several
copy/paste steps and can lose its source context.

**First version:** selecting text in a rendered lesson or source excerpt offers
Ask the teacher and Add quotation to notebook. The first prepares an editable
message draft; it does not send automatically. The second inserts a clearly quoted
passage with its available citation and a return link. Provide ordinary buttons
and a keyboard equivalent alongside the selection action.

**Acceptance:** select a passage, prepare a question, and add it to notes without
losing the original citation. The saved source text is unchanged. Initial support
is for app-rendered text; selection inside a browser-native PDF viewer is not
promised. Private notes are not automatically fed into teaching or scoring.

## UI07 - Practical notebook editing tools

**Problem:** the shared notebook currently provides a plain textarea, which becomes
difficult to organize as a course grows.

**First version:** small Markdown controls for headings, lists, emphasis, links and
code; optional safe preview; heading navigation; and find/next match within notes.
Preserve the caret and editor scroll position per course. Keep Save now, autosave
and a visible unsaved/saved/error state.

**Acceptance:** format and navigate several pages of notes, switch lessons, and
resume writing at the same place. Preview never executes HTML or code. Preserve
existing text and normal undo/redo; no AI rewriting or new document format.

## UI08 - Compare and resolve conflicting notebook edits

**Decision:** rejected by the user because the proposal is unclear. Retained as
history; do not implement this proposal. Existing conflict safeguards remain.

**Problem:** stale-write protection currently asks the learner to copy their text
before reloading, leaving comparison and merging inconvenient.

**First version:** show My unsaved version and Current saved version side by side,
with a plain difference view and an editable merge area. Keep both versions until
the learner explicitly saves the result. If another save occurs meanwhile, repeat
the conflict check rather than overwrite it.

**Acceptance:** make different edits in two tabs, compare them, and save a manual
merge retaining both changes. Merely opening or dismissing the comparison writes
nothing. No model-based merge, silent overwrite or collaboration system.

## UI09 - Easier navigation through long teacher conversations

**Problem:** long saved discussions make finding an explanation and following a
new reply awkward.

**First version:** find-in-conversation with next/previous matches, Jump to latest,
load/show older messages in manageable groups, and Copy response actions. If the
learner scrolls upward, incoming text must not pull them back down; show a New
reply indicator instead. Preserve the existing saved history and bookmark links.

**Acceptance:** find an earlier explanation, keep reading it while a new reply
arrives, and return to the newest message deliberately. Copying excludes hidden
assessment data. This changes browsing, not tutor memory, prompts or instruction.

## UI10 - Source-reference navigation history

**Problem:** following several citations can make it difficult to return to the
page being studied beforehand.

**First version:** previous/next page controls, recent referenced pages, and Back
to previous reference within the course. Remember document and page selected
through Coeus controls. Give source buttons a short verified quotation preview
on keyboard focus or hover, with a persistent equivalent for touch users.

**Acceptance:** jump from page A to a citation on page B, then return to A without
re-entering its number. Original document/page identity stays clear. Native PDF
viewer scroll tracking and document-wide full-text search are outside this first
version; existing source access and test restrictions still apply.

## UI11 - A clearer test-taking interface

**Problem:** longer unit/chapter/course tests need better orientation and an easy
way to revisit unfinished answers.

**First version:** a numbered question navigator showing Answered, Unanswered and
Flagged for review, plus Jump to next unanswered. Before submission, summarize
unanswered/flagged questions and offer Return to test or Submit, subject to existing
submission rules. Keep choices, reasoning drafts and flags recoverable.

**Acceptance:** navigate a long issued test, flag a question, refresh and return to
it. Status reflects learner interaction only, never correctness. No hints, answer
elimination, time pressure, question replacement, threshold change or scoring change.

## UI12 - Quiet notifications and actionable task errors

**Problem:** learners need clear outcomes from background work without panels
opening unexpectedly or technical errors interrupting reading.

**First version:** a small in-app activity inbox with dismissible completion/error
notices and Open relevant task actions. Show real completed stages/batches when
available; do not invent percentages or completion times. Present errors with
what failed, what was retained, an available next action, and a copyable diagnostic
reference. Keep task details and developer traces out of ordinary reading views.

**Acceptance:** finish or fail generation while reading: panes and scroll positions
stay put, and the notice opens the correct task. Retry/cancel remain explicit;
notifications never trigger paid retries, browser notification permissions or
changes to billing/usage rules.

## UI13 - Clearer settings and connection state

**Problem:** connection, appearance, usage and diagnostic controls share a large
settings surface; saved configuration and a successful connection check can be
mistaken for the same thing.

**First version:** group settings into Connection, Appearance, Usage and Local data.
Show a compact provider/model summary, unsaved-setting indicators, and distinct
Saved key / Not configured / Last checked states. Explain custom endpoint/model
fields inline, preserving the existing explicit connection check and error detail.

**Acceptance:** change a setting, see whether it is saved, and identify the selected
model without reopening every field. Last checked is dated and does not imply
current quota or correctness. Keys remain masked and are never copied into notices.
No new providers, provider profiles, pricing model or automatic capability calls.

## UI14 - Reading comfort and visual inspection controls

**Problem:** font size/theme controls do not address every long-reading preference,
and small diagrams can be hard to inspect inside a narrow pane.

**First version:** adjustable line spacing and text measure, a reading-settings
preview/reset, and a zoomable in-app view for saved diagrams/charts/source-page
images. Keep captions, text alternatives and source links accessible when zoomed;
restore focus and scroll position when closing the expanded visual.

**Acceptance:** improve paragraph spacing and inspect a dense chart without
changing its data or regenerating it. Preferences survive refresh. No wording
simplification, source alteration, image generation or external viewer dependency.

## Common acceptance conditions

- Preserve strict mastery gates, fixed questions/scoring and test isolation.
- Preserve existing notes, bookmarks, drafts, citations and navigation state.
- Support keyboard, touch, narrow screens, zoom, light/dark themes and reduced motion.
- Preferences and convenience controls must not expose keys or send private text
  to another service. An explicitly sent tutor message uses the already configured
  provider and ordinary usage rules; preparing it alone makes no API call.
- No changes to the previous round's approved/deferred decisions are implied.
- Verify UI changes manually in a rendered browser, alongside appropriate automated
  checks; the previous round's acceptance does not validate these future changes.

## Implementation grouping for accepted scope

1. **Workspace and navigation:** UI01-UI04.
2. **Reading and writing:** UI06-UI07 and UI09-UI10.
3. **Interaction polish:** UI11-UI14.

Each group will have its own changelog entry and manual validation checkpoint.
UI05 is deferred and UI08 is rejected; neither belongs to these groups. This
scope is being implemented by group. See the [implementation and validation record](implementation-groups.md).
