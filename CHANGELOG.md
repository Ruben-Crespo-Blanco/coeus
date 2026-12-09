# Changelog

Changes are grouped by manually validated implementation section. A completed
implementation is not marked manually accepted until the user validates it.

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
  were left to manual testing and accepted by the user on 10 December 2026. See the [manual checklist](docs/implementation-sections.md#course-notebook-and-pane-layout-validation).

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
  were left to manual testing and subsequently accepted by the user. See the [follow-up checklist](docs/implementation-sections.md#large-course-and-reading-workspace-follow-up-validation).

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
- Manual checks: [Section 4 checklist](docs/implementation-sections.md#section-4-manual-validation).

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
- Manual checks: [Section 3 checklist](docs/implementation-sections.md#section-3-manual-validation).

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
  who accepted all manual sections on 10 December 2026; see [the accessibility record](docs/accessibility-section-2.md).
- **F07:** progress/evidence dashboard, prerequisite explanations, due-review status
  without revoked access, and disclosed exact-set passing requirements.
- Archives now include item versions, reports, and revision history. Section 1
  archives remain importable. Schema upgrade saves a pre-migration snapshot.
- Added approved F19 visual course explanations to Section 4.
- Manual checks: [Section 2 checklist](docs/implementation-sections.md#section-2-manual-validation).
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
- Validation steps and boundaries: [Section 1 checklist](docs/implementation-sections.md#section-1-manual-validation).
- Sections 2–4 are planned, with no features from those sections marked complete.

## Prototype baseline

- PDF-derived courses, cited lessons, provider adapters and OS-keyring credentials.
- Persistent tutoring, objective multi-select tests, prerequisite gates and recall.
- Cached generation stages, structured diagnostics, configurable study workspace,
  and active-test study restrictions.
