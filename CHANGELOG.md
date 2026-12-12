# Changelog

Changes are grouped by manually validated implementation section. A completed
implementation is not marked manually accepted until the user validates it.

## Round 03 LP06 — model roles and safe request inspection

Implemented: 13 December 2026. Isolated browser walkthrough passed; user validation pending.

- Added five explicit inherit/override model roles, endpoint-bound credentials,
  admitted route snapshots and ordinary resume that retains its original model.
  Explicit current-settings resume creates a new route revision without fallback.
- Added approximate source/history/context manifests, privacy-filtered inspection,
  route provenance in usage and optional shared allowances across all models/checks.
- Kept cached content credential-free. Fixed a cached-lesson restart regression,
  explicit reroute UI wiring and source-page metadata mapping found during checks.
- Verification: 207 full backend regressions, seven final targeted routing/privacy/
  budget cases, 78 frontend checks and the documented synthetic browser walkthrough.
  No paid calls or actual learner data were used; live compatibility/cost quality
  remain unverified. Vision automation is not enabled by these text-route settings.

## Round 03 LP04 — open practice milestone

Implemented: 13 December 2026. Review/drawing browser walkthrough passed; user
validation pending. Isolated execution remains pending; LP04 is not complete.

- Added immutable cited text/proof/code/drawing problems with private committed
  solutions, rubric-based advisory feedback, draft recovery and saved attempts.
- Reused deliberate hint levels and explicit reveal. Practice never awards mastery
  or changes objective scores, prerequisites or recall. Code review is labelled
  Code not run; drawing review uses its required text description and sends no image.
- Added keyboard/coordinate and pointer drawing, Undo/Clear, bounded normalized
  PNG/JPEG storage, schema-10 archive validation and explicit restored-session resume.
- Fixed a browser-discovered drawing race after Undo and added a causal regression.
- Verification: nine practice cases, eight shared-assistance cases, 75 frontend
  checks and the documented synthetic walkthrough. Execution/isolation checks follow
  in Section C; live provider and assistive-technology quality remain unverified.

## Round 03 LP03 — deliberate tutor assistance

Implemented: 12 December 2026. Tutor browser walkthrough passed; user validation pending.

- Added clarification, three explicit hint rungs and requested worked explanations
  tied to saved reasoning attempts. Independent checking rejects incorrect levels
  and unrequested reveals; help records never update objective test progress.
- Preserved drafts, cited help history, reveal state and older-attempt links. Tutor
  context receives separate assistance evidence without treating it as unaided work.
- Added schema-9 persistence/archive validation, explicit continuation for imported
  unfinished help and idempotent recovery before/after response publication.
- Verification: 190 backend regressions plus two additional recovery cases, 72
  frontend checks and the documented synthetic browser walkthrough. LP04's problem
  integration follows separately; semantic hint quality still needs live validation.

## Round 03 LP02 — explanatory concept connections

Implemented: 12 December 2026. Isolated browser walkthrough passed; user validation pending.

- Added cited concept-relation generation and independent checking, accessible
  endpoint validation, evidence revision checks and visibility APIs.
- Added relation report integration and schema-8 archive/storage support.
- Added a bounded, zoomable SVG map and equivalent keyboard-operable list, scope
  filters, paged lessons/relations, saved selection, notebook quotes and dismiss/
  restore. Cross-course model use requires explicit selection and a build action.
- Verified with seven connection tests, 17 combined diagnostic/archive/connection
  regressions, 70 frontend checks and the documented synthetic browser walkthrough.

## Round 03 LP01 — optional diagnostic probing

Implemented: 12 December 2026. Isolated browser walkthrough passed; user validation pending.

- Added bounded, cited diagnostic prompts, saved choices/reasoning, skip/stop/resume,
  recoverable drafts and explicitly applied/dismissed advisory teaching focus.
- Enforced four main prompts plus one clarification, stable response IDs, evidence
  revision checks and the existing locked-content/active-test boundaries. Diagnostics
  never update mastery, failed items, course order or recall dates.
- Added version-7 storage, pre-upgrade snapshots, compatible archive import/export,
  diagnostic-reference validation and cascading cleanup; restored preparation waits
  for explicit continuation.
- Added a reusable isolated browser fixture with synthetic providers and a live-call
  guard. This is the LP08 foundation, not completion of browser automation/packaging.
- Verification: 177 backend tests, 69 frontend checks, lint/format/syntax checks and
  the [LP01 learner walkthrough](docs/round-03-learning-workbench/implementation-record.md).
  No paid calls or actual learner data were used. The remaining plans are in progress.

## Round 03 implementation plans — 12 December 2026

- Added [eight separate implementation plans](docs/round-03-learning-workbench/README.md)
  covering diagnostic probing, explanatory connections, graduated hints, richer
  neutral practice, performance-informed recall, model routing/context inspection,
  source figures/demonstrations and packaged distribution/browser regressions.
- Defined learner flows, implementation slices, persistence/access boundaries,
  rollout dependencies and validation criteria, organized into four review sections.
- Planning only: these features are not implemented or marked user-validated.
  No application code, learner records or accepted progression rules changed.

## All delivered features accepted — 12 December 2026

- Recorded the user's instruction to mark all implemented features as done.
- Signed off Round 02 Groups 1–3, tutor/illustration and generation follow-ups,
  fresh/prepared tests, automatic recovery, backend simplification, first-use audit
  fixes and teacher-pane scrolling. Round 01 retains its earlier acceptance date.
- Updated feature decisions, checklists and documentation status. UI05 remains
  deferred, UI08 rejected, and other recorded future/deferred scope is unchanged.
- This acceptance supersedes pending-user-validation labels in the historical
  entries below. It adds no claims of agent-run live-provider or accessibility
  checks. See the [acceptance record](docs/acceptance-2026-12-12.md).
- Documentation only; no application code or learner data changed.

## Teacher pane scrolling correction

Implemented: 12 December 2026. Status: browser verification passed; user confirmation pending.

- Fixed clipped teacher content when discussion controls and the message editor
  exceed the pane height. The complete teacher body now uses one scroll surface;
  its contents do not shrink into an inaccessible area.
- Made that surface keyboard-focusable and kept discussion navigation visible
  while scrolling. Updated latest/older-message navigation and incoming-reply
  position preservation to use the same scroll surface.
- Verified pointer and keyboard scrolling, search, editor reachability and Jump to
  latest in an isolated browser with 90 synthetic saved replies. All 69 frontend
  checks passed, including scroll preservation/new-reply navigation. No paid API
  calls or actual learner records were used. Hard-refresh to load the updated UI.

## Round 02 — UI Groups 2 and 3

Implemented: 12 December 2026. Status: automated and isolated-browser checks passed;
user manual acceptance pending. See the [group record and checklists](docs/round-02-ui-qol/implementation-groups.md#group-2--reading-notes-discussion-and-references).

- Group 2: passage selection/button actions prepare editable tutor drafts or cited
  notebook quotations; Markdown editing/preview, heading/search controls and editor
  position recovery; discussion search/older groups/copy/latest/new-reply controls;
  original-page reference navigation/history and quotation previews.
- Group 3: numbered test navigation, recoverable review flags, next-unanswered and
  explicit submission review; quiet dismissible activity inbox and task diagnostics;
  grouped settings with model/save/key/check states; reading spacing/measure preview
  and reset; inspection/zoom for saved visuals with captions, alternatives and sources.
- Fixed issues found during the learner walkthrough: native formatting/quotation
  undo while busy, initial previous-message search, preserving earlier discussion
  windows on arrival, stale page controls across source changes, citation navigation
  from expanded visuals, and cancelled tasks advertising an obsolete retry time.
- Preserved mastery gates, objective grading, test isolation, private preparation
  ahead and existing recovery/usage limits. UI05 stays deferred; UI08 stays rejected.
  Flags extend existing draft JSON; no database schema migration is required.
- Verification: 172 backend tests, 69 frontend checks, lint/formatting, JavaScript
  syntax checks and per-group learner browser walkthroughs. Synthetic profile only;
  no actual learner data, real credentials or paid API calls. Manual checklists
  record remaining multi-page/native PDF, responsive and assistive-technology checks.

## First-use workflow fixes

Implemented: 12 December 2026. Status: automated and isolated-browser verification passed; user manual acceptance pending.

- Fixed A01–A09 from the [workflow audit](docs/quality/2026-12-12-first-use-workflow-audit.md#resolution-and-verification).
- Restored archive compatibility with exam and lesson-prefetch tasks, retaining
  strict task/configuration validation and the existing archive format.
- Preserved test feedback, open history and reading position through background
  remediation; refresh current teaching after submission without moving the reader.
- Made scrolling/focus account for the sticky test toolbar's actual height and
  bounded its prepared-material list so it does not grow over the whole workspace.
- Aligned resumed/cross-lesson practice with its canonical lesson URL. Added public
  title-only context and clear purpose labels to active tests and history entries.
- Added inline model readiness/setup guidance that preserves an import, and a
  course-ready Start learning action that opens the next lesson directly while
  generation tasks remain minimized.
- Replaced completion's alert dead end with revisiting guidance and the existing
  next recall date. Empty review queues show the date; open history refreshes after
  submission and distinguishes mastery checks from neutral practice.
- Verification: 171 backend tests, 62 frontend checks, lint, formatting, JavaScript
  syntax checks and the isolated browser walkthrough passed. Regression coverage
  includes an archive round trip and delayed remediation for ordinary/resumed tests.
  No paid API calls or actual learner data were used; no data migration was needed.

## First-use workflow assessment

Assessed: 12 December 2026. Status: report complete; findings subsequently corrected in the entry above.

- Walked a clean, isolated profile through setup, import, lessons, tutor, course
  notes, test refresh/retry, progression, historical practice and backup preview.
- Reproduced four bugs: archives reject current task kinds, background remediation
  hides submitted feedback, the sticky toolbar obscures lesson text, and refreshed
  cross-lesson practice can leave the displayed lesson inconsistent with its URL.
- Recorded five additional usability findings and a prioritized correction order.
  [Full audit](docs/quality/2026-12-12-first-use-workflow-audit.md).
- Used synthetic model responses/credentials and a disposable profile. No actual
  learner records, API credits or production implementation were changed.

## Backend simplification

Implemented: 12 December 2026. Status: automated validation passed; manual acceptance pending.

- Completed the four-stage readability refactor into `api`, `learning`,
  `assessment` and `generation`, with shared database, policy, schemas, runtime,
  materials and archive owners. Removed the retired `backend/src` tree and old
  route factories; updated the launcher and existing callers.
- Reduced substantive backend modules from 39 to 31 and the application module
  from 498 to 155 lines. Extracted named course/planning operations; consolidated
  lesson and fresh-question checking/repair into one workflow. No backend import
  cycles remain in the one-time static review.
- Put ready-form inventory, Begin test, preloading and atomic preparation/issuance
  under assessment preparation. Kept deterministic grading separate from question
  generation and mastery/recall recording.
- Registered feature task functions explicitly. Kept durable retry/cancellation
  in the scheduler and structured-output repair in the engine. Provider factories
  accept settings mappings; internal jobs no longer fabricate HTTP requests.
- Gave saved-state cleanup to its owning modules and kept course purge coordinated
  within one transaction. Preserved HTTP contracts, prompt/cache identities,
  persisted stage names, SQLite/archive formats, credential scope and learner data.
- Added [backend navigation](backend/README.md), updated architecture documentation,
  and recorded the outcome in the [simplification plan](docs/architecture/backend-simplification-plan.md).
- Verification: existing backend suite (170 tests), frontend suite (56 checks),
  lint and formatting passed. No new test suite, checking framework, dependency,
  migration or paid provider call was introduced.

## Prepared study inventory, single-action tests and preparation ahead

Implemented: 12 December 2026. Status: manual/live-provider validation pending.

- Added a saved assessment/material inventory independent of recent generation jobs.
  Ready unattempted tests remain discoverable and usable without regenerating them,
  including when their original task is no longer available. Track preparation,
  ready/attempt states, generated lessons and locked future material.
- Moved Begin test beneath the current title above the adjustable panes. One action
  uses a ready test or waits and opens automatically; pending intent survives reload.
  Keep studying withdraws auto-opening while retaining the prepared work. Ready
  tests require no provider call or credential lookup.
- Added default private preparation of the current lesson test, remaining current
  chapter lessons/review test, and next chapter material. Requested work and current
  tests take priority. Future lessons stay unintroduced/locked; issuance gates and
  fresh-question grading rules remain enforced. Repeated scheduling reuses work and
  respects explicit cancellation.
- Added cooperative generation checkpoints during tests. In-flight provider calls
  can finish accounting, then pause before publishing or starting more work. This
  avoids discarding already-billed background generation to enter a ready test.
- Existing provider/source policies, spending limits and recovery behavior apply.
  No paid calls made during verification.
- Verification: full backend suite passed (170 tests); 56 frontend checks, lint,
  formatting and JavaScript syntax checks passed. Follow-up inventory checks passed
  in the 11-test prepared-learning suite. Existing saved preparations were inspected
  read-only; no learner records or API credits were used for that inspection.
- Manual checks: [smooth study flow](docs/assessment/smooth-study-flow.md).

## Automatic generation recovery and learner-facing progress

Implemented: 11 December 2026. Status: live-provider validation pending.

- Diagnosed `b6b2af6bde66489fbf83594c32faede7`: novelty, difficulty and key failures
  were being sent through the same generic repair prompt. Repairs now carry precise
  failed-check names, avoid rejected prompts, and checkpoint one question at a time.
  The blind verifier's key is never provided to the author.
- Added durable automatic retries for content/format and temporary service failures,
  with saved backoff, restart recovery, cancellation and scoped legacy-test adoption.
  The worker stays available for other work while retries wait.
- Added saved access/credit/usage waiting states and continuation with current
  connection settings. Existing usage and spending guards remain in force.
- Limited automatic retry cycles to six unsuccessful cycles per task per 24-hour
  window by default, then deferred recovery to the next window; displayed the next
  attempt time and added optional Try now. Additional model calls may be billed.
- Replaced learner-facing validator failures with preparation progress. Technical
  diagnostics remain available on demand. Tasks stay minimized; stale snapshots no
  longer replace newer recovery states. Private retry state is included in local
  archives and removed on course purge.
- Verification: full suite passed (159 backend tests); 51 frontend checks, lint and
  formatting passed. No paid calls; live-provider acceptance remains pending.
- Validation details and manual checks: [automatic recovery](docs/assessment/fresh-tests.md).

## Fixed - Fresh test novelty rejection recovery

Implemented: 11 December 2026. Status: live-provider validation pending.

- Diagnosed generation `ca9d9573a6c349adbd22c89d8d10e961` read-only: all three
  answer keys and coverage checks passed, but all three scenarios failed novelty.
- Strengthened authoring instructions to require different reasoning situations,
  rather than renamed people, classroom framing or museum panels. The verifier
  still permits the same objectives and factual evidence while rejecting paraphrases.
- Added one bounded automatic replacement round, preserving valid questions and
  rechecking the merged bank blindly. Persistent failures retain a private,
  preparation-specific draft and rejected IDs for targeted resumption.
- Per-question diagnostics identify the failed checks without exposing verifier
  keys. Failed/resumed fresh checks no longer invalidate earlier accepted banks.
  Private drafts survive Trash/restore and clear on success or permanent deletion.
- Verification: full backend suite passed (151 tests); lint and formatting passed.
  No paid calls or manual learner-record changes. See the updated
  [fresh-test validation checklist](docs/assessment/fresh-tests.md).

## Fresh scored tests and a historical practice bank

Implemented: 11 December 2026. Status: manual validation pending.

- Every new mastery, cumulative and due-recall attempt generates fresh questions;
  fixed coverage and grading requirements remain. Duplicate and near-duplicate
  checks plus blind novelty/key/coverage audits block reused or invalid scenarios.
  Failed generation cannot fall back to old questions.
- Added durable, resumable test preparation with explicit start, private per-concept
  progress, scope binding and transactional single-use issuance. Active-test refresh
  restores the same questions and draft. Tasks remain minimized by default.
- Added the course practice bank, derived from previously issued ordinary/recall
  questions including left and historical attempts. Practice requires no model call
  and changes no mastery, prerequisites, remediation, learning gaps or recall timing.
  Retired items, unissued drafts and held-out evaluations are excluded.
- Scoped failed-bank cache rejection to the current proposal, preserving earlier
  accepted banks. Practice is excluded from scored dashboard/review/tutor recency.
- Updated lesson assessment controls, documentation and tests for the revised policy.
  Existing historical tests and scores are retained.
- Verification: 149 backend tests and 48 frontend checks passed; cache-recovery
  hardening additionally passed 20 targeted recovery checks. No paid API calls.
- Manual checks: [fresh tests and practice bank](docs/assessment/fresh-tests.md).

## Fixed - Recovery from independent assessment disagreement

Implemented: 10 December 2026. Status: live generation validation pending.

- Diagnosed generation `1838b5597d714902a0ca2b6df33ff528`: AssessmentAudit rejected
  unpublished question q3 on every recorded attempt. Read-only inspection verified
  recovery can retain the two unaffected questions; no learner records were altered.
- Valid independent disagreement now stops judge-repair retries. Lesson generation
  performs one bounded targeted replacement round, preserves unaffected questions,
  count/skill/difficulty targets and multi-answer requirements, then checks the
  complete merged bank blindly again. Persistent disagreement still blocks publication.
- Retained private provisional banks/disputed IDs for resumption, including compatible
  pre-fix failures. Published lessons/issued tests, grading and gates are unchanged.
  Private state clears on success or permanent deletion and survives Trash/restore.
- Verification: full suite 140 passed, followed by recovery/deletion checks including
  one additional cleanup test (141 backend tests covered). No paid provider calls.
- Instructions and checks: [assessment recovery](docs/round-02-ui-qol/assessment-generation-recovery.md).

## Tutor references, draft recovery and illustration legibility

Implemented: 10 December 2026. Status: manual follow-up validation pending.

- Replaced cramped relationship graphics with wrapping labelled cards. Added chart
  ticks/grid, readable axis labels, source-item labels and exact-value tables.
  Legacy static datasets are no longer obscured by misleading identity sliders.
- New illustrations require purpose/reading guidance and named links. Explicit
  checked replacement keeps old illustrations until new ones validate successfully.
- Added per-reply opt-in external research using fixed Wikipedia/Europe PMC APIs,
  explicit public keywords, saved evidence and authoritative external-source labels.
  Empty/unavailable results are disclosed. Global research disable, test isolation,
  strict progression, scoring and course lesson-source policies remain intact.
- Fixed draft-only chat states: failed transcript refreshes retry, stale running
  events cannot resurrect completed previews, and interrupted pending messages
  become retryable after restart. Recent inspected replies were already saved.
- Verification: 137 backend tests and 45 JavaScript tests; lint/format/syntax pass.
  Provider replies and retrieval transports were mocked; no paid model calls or
  learner-topic searches. Live rendered and accessibility checks remain manual.
- Instructions and checks: [tutor/visual follow-ups](docs/round-02-ui-qol/tutor-and-visual-followups.md).

## Fixed - Existing-course navigation after library refresh

Implemented: 10 December 2026.

- Fixed a Group 1 regression where rebuilding the library detached the active
  outline before later lookups. Course initialization then failed, interrupting
  Continue learning and lesson navigation. The live outline is now parked in a
  connected hidden container before wrappers are replaced, then moved back intact.
- Continue learning explicitly reopens course material when resuming from a layout
  where that pane was closed. Backend-selected lesson/recall targets and strict
  prerequisite gates remain unchanged.
- Added connected-DOM regressions for existing-course load, repeated list refresh,
  empty/filter states, and Continue learning for lesson/recall targets. All 42
  JavaScript tests pass, with syntax/lint/format checks. Existing backend coverage
  remains 132 tests from the Group 1 run; no backend code changed in this fix.
- Read-only checks of the three saved courses found matching plan/database lesson
  sequences and valid next-step lesson routes. No learner records were changed.

## Round 02 Group 1 - Workspace and navigation

Implemented: 10 December 2026. Status: manual validation pending.

- **UI01:** pointer/keyboard pane dividers, draggable title-bar ordering and explicit
  earlier/later/narrower/wider controls. Validated per-course device-local layout
  preferences and measured responsive rows preserve readable sizes.
- **UI02:** four study presets, one personal layout per course, Reset layout and
  temporary Focus pane/Restore workspace. Utility panels hide without losing state;
  test isolation overrides focus, presets and layout controls.
- **UI03:** outline title filter, jump-to-current, expand/collapse, saved branch and
  sidebar state, course/chapter/unit breadcrumb, and previous/next lesson navigation.
  A locked next step explains the requirement and stays non-actionable.
- **UI04:** library title search, recent/alphabetical/creation sorting, pin/unpin,
  device-local opening timestamps, clear/no-results states and preservation of the
  active course/outline even when excluded by the current filter.
- Frontend-only implementation; no schema, grading, mastery, access-policy or
  provider-call changes. Groups 2-3 remain unimplemented, UI05 deferred/UI08 rejected.
- Verification: 132 backend tests and 40 JavaScript tests, plus lint/format/syntax
  and local documentation-link checks. No paid provider calls. Native rendered,
  PDF and accessibility checks remain manual under the recorded tool limitation.
- Manual checks: [Round 02 Group 1](docs/round-02-ui-qol/implementation-groups.md#group-1-manual-validation).

## Round 02 decisions recorded - 10 December 2026

- Accepted UI01-UI04, UI06-UI07 and UI09-UI14 (12 features).
- Deferred UI05 (command palette/shortcuts).
- Rejected UI08 (notebook conflict comparison) because the proposal was unclear;
  retained existing stale-write protection and recovery.
- Updated the decision list and implementation grouping to exclude deferred and
  rejected proposals. Documentation-only update; implementation has not started.

## Round 02 UI proposal review - 10 December 2026

- Added fourteen UI/quality-of-life proposals (UI01-UI14), each with scope,
  acceptance checks and an awaiting-review decision. No feature implementation
  or approval is implied. Strict mastery progression remains a core requirement.
- Organized the accepted first round and its validation/accessibility records
  under `docs/round-01-core-learning/`, with the new proposals under
  `docs/round-02-ui-qol/`. Added a documentation index and updated internal links.
- Documentation-only change; application code and learning policies are unchanged.

## Manual validation accepted - 10 December 2026

- The user validated all manual implementation sections and follow-up checklists:
  Sections 1-4, feedback/navigation changes, large-course/visual/source-reference
  work, and the course notebook/adaptive pane layout.
- Recorded all checklist items as user-validated and updated roadmap/accessibility
  acceptance status. No additional automated or browser tests were run for this
  documentation-only update. Browser/assistive-technology configuration details
  were not provided; historical tool limitations remain documented.
- This acceptance does not change deferred F13/F16 scope or establish formal
  accessibility conformance, calibrated assessment quality or learning efficacy.

## Unreleased - Course notebook and adaptive pane layout

Implemented: 10 December 2026. Status: manually validated and accepted by the user on 10 December 2026.

- Added a main-workspace course notebook with one autosaved document shared across
  all lessons and the course overview. Existing lesson notes/bookmarks are grouped
  by course in the pane; course search and Markdown export include personal writing.
- Added revision checks against concurrent overwrites, explicit Save now, browser
  recovery of unsaved text, and saving before navigation, tests and notebook export.
  Conflicts retain the editor text and require explicit reload before replacement.
- Closed panes now leave the grid entirely. Toolbar controls reopen material,
  teacher, reference and notebook panes; remaining panes share the available space.
  Responsive one/two/three/four-column arrangements use the workspace width,
  including a full-width final pane in a three-pane two-column arrangement.
- Schema/archive version 6 persists course notebook text/revisions with normal
  Trash/restore behavior. Version 2-5 learning archives remain supported. Existing
  version-5 profiles receive a consistent `before-course-notebook-*.sqlite3` backup.
- Course notebooks obey active-test and deleted-course gates, stay separate from
  generated teaching and grading, and never enter tutor prompts. Browser recovery
  text is private device-local storage and is removed after successful saving.
- Verification: 132 Python tests and 32 JavaScript tests, lint, formatting and
  syntax checks. No paid provider calls. Live browser/reflow/screen-reader checks
  were left to manual testing and accepted by the user on 10 December 2026. See the [manual checklist](docs/round-01-core-learning/implementation-sections.md#course-notebook-and-pane-layout-validation).

## Unreleased - Large-course planning and reading workspace

Implemented: 9 December 2026. Status: manually validated and accepted by the user on 10 December 2026.

- Replaced total character/page and 48-lesson ceilings with cached bounded planning
  batches and a bounded hierarchy of summary-ordering stages, preserving one course.
  Every nonempty batch page and every planned group must be retained. Dense-page
  spans also bound downstream lesson evidence while keeping original citations.
- Generation tasks remain minimized until explicitly opened. New task details
  default to collapsed; sidebar counts show active work and tasks needing attention.
- Saved visual aids render inline beside their relevant lesson passage. Original
  page illustrations now use locally rendered PNG snapshots, with captions,
  alternatives and original-page links. Added PDFium/Pillow runtime dependencies.
- Added a third independently collapsible source-reference pane with document/page
  selection, immediate retained-PDF viewing, and matching-file attachment for older
  sources. Responsive layouts stack panes; tests hide/inert all study views and
  unload source embeds/snapshots. Source image endpoints enforce the same gates.
- PDF folder selection visibly excludes unsupported files by default. Verified the
  user's Planetologia PDFs locally: 10 files, 90 pages, 234,883 characters, 16
  planning batches, all extracted text retained. No paid provider calls were made.
- Upload byte/file-count safeguards and user-configured usage limits remain in
  effect. Large imports require more API calls; local resources/provider capability
  still constrain practical size. This is not a claim of infinite resources.
- Validation: 127 Python tests and 28 JavaScript tests; lint, format and syntax
  checks. Live model quality, native PDF, browser and assistive-technology checks
  were left to manual testing and subsequently accepted by the user. See the [follow-up checklist](docs/round-01-core-learning/implementation-sections.md#large-course-and-reading-workspace-follow-up-validation).

## Unreleased - Section 4: reference tools, visual learning, and evaluation

Implemented: 9 December 2026. Status: manually validated and accepted by the user on 10 December 2026.
Historical browser-tool limitations remain documented.

- **F14:** contextual search over unlocked teaching, cited sources, discussion and
  personal notes; anchored bookmarks with immutable quotation/citation snapshots;
  editable personal notes and explicit cited Markdown export. No grading input.
- **F15:** safe DOM-based MathML subset with text alternatives, fenced code,
  structured lists and tables. Unsupported syntax stays visible; no HTML execution.
- **F16A:** multi-PDF/folder selection with file exclusion and validation manifest;
  duplicate/path/aggregate checks before generation; original document/page citation
  provenance, including same-named files. Single-PDF course reuse is preserved.
- **F17:** local readiness/launch command and Windows shortcut, matching-instance
  reuse, one process per profile, and documented manual update/backup/rollback.
  No automatic install/update or public hosting.
- **F18:** optional checked immediate/delayed/transfer forms, held out from ordinary
  practice, single-use and separate from mastery/unlocks. Explicit deidentified
  observation export and opt-in bounded active-view timing, off by default. Missing
  observations remain missing; no causal improvement or measured-attention claim.
- **F19:** saved, cited diagrams, line charts/data tables, bounded arithmetic
  interactives and retained original PDF pages, with text alternatives and separate
  source/numerical checks. Application-owned renderers only; no external raster
  service, arbitrary JavaScript, OCR, cropping, or automatic figure interpretation.
- Schema/archive version 5 includes notebook/citations, visuals/audits, evaluation
  forms/attempts and recorded time, while preserving local timing consent and
  usage accounting on restore. Older learning archives remain supported. A
  pre-upgrade SQLite snapshot protects existing version-4 profiles.
- New reference/visual/evaluation paths respect prerequisite and active-test gates;
  study embeds unload during tests. Timing metadata cannot expose study resources.
- Verification: **121 Python tests and 24 JavaScript tests pass**; lint, formatting,
  and JavaScript syntax checked. No paid provider calls were made. Browser/native
  PDF, reflow and screen-reader checks were manual and subsequently user-accepted.
- Manual checks: [Section 4 checklist](docs/round-01-core-learning/implementation-sections.md#section-4-manual-validation).

## Unreleased — Section 3: adaptive study, review, usage, and evidence

Implemented: 9 December 2026. Status: manually validated and accepted by the user on 10 December 2026.

- **F08:** adaptive, concise, worked-example, and harder-application teaching modes.
  Tutor context includes recent objective checks and specific mistakes; one answer
  can demonstrate several discussion criteria. Failed-message retries preserve the
  originally requested mode. Scored question counts and progression gates stay fixed.
- **F09:** persistent evidence-linked assessed gaps and revisable teaching hypotheses.
  Related errors can be linked across lessons. Learner annotations/disputes preserve
  test evidence; resolution requires new aligned assessment evidence.
- **F10:** small review batches with reasons, interval rules, last-check evidence,
  and individual/bulk deferral and return. Deferral changes recommendations without
  changing due dates, scores, or prerequisites; existing recall intervals remain.
- **F11:** bounded connection/JSON checks before frontend imports, usage records per
  operation/course/connection, configured price estimates, token/spending limits,
  and explicit accounting-period reset. Every HTTP call, including repairs, checks
  limits; unknown usage blocks subsequent capped calls. Historical currency units
  are retained. The local ledger and limits survive learning archive restoration.
- **F12:** optional private original-PDF retention, matching-file attachment for
  older sources, page viewing, verified quote highlighting, source-type labels,
  and side-by-side evidence for cited issues. Uploaded-only course policy is chosen
  at import and forms part of course identity. Quote matching does not establish truth.
- Archives now include PDF assets, gaps/evidence, teaching modes, source policy,
  and review deferrals. Section 1/2 archives remain importable; accounting stays local.
  The schema upgrade saves a consistent pre-migration snapshot.
- Verification: 110 Python tests and 20 JavaScript tests pass, with lint, formatting,
  and syntax checks. No paid provider calls were made. Browser/native-PDF and
  screen-reader checks were manual and subsequently user-accepted.
- Manual checks: [Section 3 checklist](docs/round-01-core-learning/implementation-sections.md#section-3-manual-validation).

## Section 2: trustworthy study flow

Status: manually validated and accepted by the user on 10 December 2026.
Section 1 was accepted before starting this section.

- **F03:** reports on lesson passages, teacher replies, and issued questions;
  duplicate cases linked by item/version; report text excluded from independent
  verifier inputs. Two consistent blind question checks are required for retirement.
  Teaching revisions retain originals and need a separate source check. No report
  regrades attempts or changes objective requirements, readiness, mastery, or access.
- **F04:** versioned items, objective/skill/difficulty metadata, near-duplicate and
  distractor checks, and optional generation of a checked reserve per required
  slot. Independent solving also checks equivalent coverage and difficulty. Tests
  prefer unseen versions and stop if a required slot lacks a verified alternative.
- **F06:** skip navigation, dialog/source/test/result focus management, more legible
  text colors, reduced-motion scrolling, small-screen layout adjustments, and less
  disruptive live announcements. Actual browser and screen-reader testing was left to the user,
  who accepted all manual sections on 10 December 2026; see [the accessibility record](docs/round-01-core-learning/accessibility-section-2.md).
- **F07:** progress/evidence dashboard, prerequisite explanations, due-review status
  without revoked access, and disclosed exact-set passing requirements.
- Archives now include item versions, reports, and revision history. Section 1
  archives remain importable. Schema upgrade saves a pre-migration snapshot.
- Added approved F19 visual course explanations to Section 4.
- Manual checks: [Section 2 checklist](docs/round-01-core-learning/implementation-sections.md#section-2-manual-validation).
- Verification: 92 Python tests and 14 JavaScript tests pass, along with lint,
  formatting, and syntax checks. Live browser checks could not complete: after
  authorization, Windows browser automation stopped for unsupported URL-policy
  enforcement. Manual keyboard/screen-reader/reflow checks were subsequently accepted by the user.

### Feedback updates — 9 December 2026

- Test feedback now uses green for correct selections, red for incorrect
  selections, amber for missed correct answers, and neutral styling for unselected
  incorrect options. Every state has an explicit text label and light/dark styling.
- Generation tasks can be minimized individually, dismissed while running or
  finished, or hidden together using Minimize panel. Dismiss finished tasks and
  Show dismissed tasks provide bulk controls. Dismissal never cancels work;
  individual visibility preferences persist in this browser.
- Moved the active course outline directly under its course in the left sidebar.
  The outline, chapters, and units are collapsible; the current lesson is highlighted
  and its branch opens automatically. Collapse choices survive in-page updates.
  The reading panel has more room and a bounded text width.
- Verification: 17 JavaScript tests and syntax checks pass, including answer-state
  labels, task visibility across polling/reload, and sidebar navigation. Rendered
  browser checks were left to the user due to the recorded environment limit and
  subsequently accepted on 10 December 2026.

## Section 1: recovery and dependable local storage

Implemented: 8 December 2026. Status: accepted by the user.

- **F01:** local autosave for unsent tutor messages, test choices and reasoning,
  last lesson, and reading position; Resume action; recovery without grading.
- **F02:** persistent course, lesson, and tutor jobs; stage progress, duplicate
  request protection, cancellation, explicit resume, and interrupted-job recovery.
  Tutor output streams provisionally; final schema/citation checks still govern
  what is saved. Provider keys remain outside job records.
- **F05:** versioned learning archive export, validated preview, transactional
  restore, and safety backups before replacement and the schema upgrade. Archives
  include learning history and drafts while excluding credentials and connection
  preferences. Course deletion now moves to Trash with restore and confirmed purge.
- Added backend and simulated frontend regressions for these recovery paths.
- Verification: 79 Python tests and 12 JavaScript tests pass; Ruff lint/format
  checks and JavaScript syntax checks pass. Live provider and visual browser
  validation were left to manual testing and subsequently user-accepted.
- Existing synchronous APIs remain available; the frontend uses background jobs.
- Validation steps and boundaries: [Section 1 checklist](docs/round-01-core-learning/implementation-sections.md#section-1-manual-validation).
- Sections 2–4 are planned, with no features from those sections marked complete.

## Prototype baseline

- PDF-derived courses, cited lessons, provider adapters and OS-keyring credentials.
- Persistent tutoring, objective multi-select tests, prerequisite gates and recall.
- Cached generation stages, structured diagnostics, configurable study workspace,
  and active-test study restrictions.
