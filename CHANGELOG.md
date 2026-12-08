# Changelog

Changes are grouped by manually validated implementation section. A completed
implementation is not marked manually accepted until the user validates it.

## Unreleased — Section 2: trustworthy study flow

Status: implemented; manual validation pending, including rendered accessibility
checks. Section 1 was accepted before starting this section.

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
  disruptive live announcements. Actual browser and screen-reader validation is
  still pending; see [the accessibility record](docs/accessibility-section-2.md).
- **F07:** progress/evidence dashboard, prerequisite explanations, due-review status
  without revoked access, and disclosed exact-set passing requirements.
- Archives now include item versions, reports, and revision history. Section 1
  archives remain importable. Schema upgrade saves a pre-migration snapshot.
- Added approved F19 visual course explanations to Section 4.
- Manual checks: [Section 2 checklist](docs/implementation-sections.md#section-2-manual-validation).
- Verification: 92 Python tests and 14 JavaScript tests pass, along with lint,
  formatting, and syntax checks. Live browser checks could not complete: after
  authorization, Windows browser automation stopped for unsupported URL-policy
  enforcement. Manual keyboard/screen-reader/reflow validation is still required.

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
  browser validation remains pending due to the previously recorded environment limit.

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
  validation remain manual.
- Existing synchronous APIs remain available; the frontend uses background jobs.
- Validation steps and boundaries: [Section 1 checklist](docs/implementation-sections.md#section-1-manual-validation).
- Sections 2–4 are planned, with no features from those sections marked complete.

## Prototype baseline

- PDF-derived courses, cited lessons, provider adapters and OS-keyring credentials.
- Persistent tutoring, objective multi-select tests, prerequisite gates and recall.
- Cached generation stages, structured diagnostics, configurable study workspace,
  and active-test study restrictions.
