# Documentation

Features delivered before Round 03 are **done and user-accepted on
12 December 2026**. See the [acceptance record](acceptance-2026-12-12.md); deferred
and rejected proposals keep their existing status.

## Feature review rounds

| Round | Focus | Status | Documents |
| --- | --- | --- | --- |
| 01 | Core learning functionality and the initial workspace | Implemented; all manual sections accepted by the user on 10 December 2026, with the recorded deferred items retained | [Decisions](round-01-core-learning/features-for-review.md), [implementation and acceptance](round-01-core-learning/implementation-sections.md), [accessibility record](round-01-core-learning/accessibility-section-2.md) |
| 02 | UI and quality-of-life refinements only | 12 accepted; Groups 1–3 done and user-accepted on 12 December 2026; Groups 2–3 checked in an isolated browser; UI05 deferred/UI08 rejected | [Decisions](round-02-ui-qol/features-for-review.md), [implementation and validation](round-02-ui-qol/implementation-groups.md) |

Round 02 uses UI-prefixed IDs so its decisions cannot be confused with Round 01's
F-prefixed IDs. Strict prerequisite/mastery progression remains a core requirement;
it is not being removed or made optional.

## Proposed implementation plans

[Round 03 — learning workbench](round-03-learning-workbench/README.md) contains eight
separate plans for diagnostics, concept connections, hints, neutral practice, recall
scheduling, model roles/context, figures/demonstrations and distribution/browser
regressions. Implementation is now in progress; per-feature status and browser checks
are tracked in the [Round 03 record](round-03-learning-workbench/implementation-record.md).
Their proposed scope is separate from the completed and accepted earlier features.

## Quality assessments

- [First-use workflow audit — 12 December 2026](quality/2026-12-12-first-use-workflow-audit.md): four reproduced bugs and five usability findings, all now corrected; includes the original observations and resolution/verification record. User acceptance recorded on 12 December 2026.

## Shared project references

- [Product and technical specification](specification.md).
- [Original frontend and pedagogy design notes](frontend-and-pedagogy.md).
- [Project setup and usage](../README.md).
- [Changelog](../CHANGELOG.md).
- [Backend simplification plan](architecture/backend-simplification-plan.md):
  four-stage implementation record and original rationale.
- [Backend navigation](../backend/README.md): where to change each workflow.

The shared references remain at the top level because they describe the product
across rounds. Review proposals, implementation checklists and acceptance records
are kept within their round folders.

Explicitly requested maintenance alongside Round 02: [illustrations, external tutor references and draft recovery](round-02-ui-qol/tutor-and-visual-followups.md). Done and user-accepted on 12 December 2026.

Generation maintenance: [unpublished assessment disagreement recovery](round-02-ui-qol/assessment-generation-recovery.md). Done and user-accepted on 12 December 2026.


Explicit assessment workflow change (outside the UI-only feature groups):
[fresh scored tests and a historical practice bank](assessment/fresh-tests.md).
Implemented on 11 December 2026; done and user-accepted on 12 December 2026.


Assessment UX follow-up: [prepared inventory, one-action tests and bounded preloading](assessment/smooth-study-flow.md).
Implemented on 12 December 2026; done and user-accepted on 12 December 2026.
