# LP05 — performance-informed recall scheduling

Prepared: 12 December 2026. Status: planned, not implemented.
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Investigate a better review interval from actual scored retrieval history while
preserving mastery, fresh questions and course gates. Start with **shadow scheduling**:
calculate recommendations without changing a single live due date. A later evaluated
activation is a separate deliverable, not an automatic consequence of adding a scheduler.

The first candidate is a reviewed, version-pinned FSRS-family implementation behind
a small pure scheduling interface. FSRS uses review history and a memory model;
its published algorithms and defaults do not prove that the same assumptions fit
Coeus's variable-length, fresh-form concept tests. Select and document the specific
algorithm/version and rating adapter before collecting comparison results.
[Primary algorithm overview](https://github.com/open-spaced-repetition/awesome-fsrs/wiki/ABC-of-FSRS).

## Observation and state contracts

- Append a `recall_observations` event per ordinary scored concept result, uniquely
  identified by attempt/concept. Include timestamp, due status, purpose, exact score,
  question count, difficulty metadata, earlier exposure and policy versions.
- Initial candidate training/evaluation eligibility: the first due scored retrieval for that
  concept on a UTC calendar day. Keep all other results for audit, but exclude early
  practice, assisted work, diagnostic answers and evaluation holdouts from updates.
- A baseline adapter replays all ordinary scored events using current interval rules
  exactly. A candidate adapter accepts the same complete immutable history, applies
  its explicit eligibility filter, and returns versioned state and
  a proposed date. Keep algorithm-specific state in versioned JSON, not in mastery.
- Proposed initial rating adapter uses pass/fail as Good/Again only; do not invent
  Hard/Easy ratings from confidence, response speed or a model's praise. This
  mapping is an experimental assumption, especially across different test lengths.

## Implementation slices

1. **Event history.** Add transactional event recording to scored progress updates,
   including cumulative tests. Migrate only reconstructible facts from attempts;
   label uncertain historical due status and exclude it from calibration. Do not
   fabricate missing timestamps, difficulty or retrieval history.
2. **Pure replay.** Implement baseline and candidate adapters with fixed clock inputs,
   versioned parameters and deterministic replay. Pin dependency/source revision,
   license and numerical fixtures. Reject invalid/nonfinite state. No model calls
   are needed for scheduling or shadow comparison.
3. **Shadow results.** Store candidate recommendations separately. Show optional
   local comparison data under evaluation tools, labelled experimental. Review queue,
   current dates, missed-item priority and test issuance continue using the baseline.
4. **Evaluation.** Define the comparison cohort, eligibility, retained-recall target,
   workload metric and minimum evidence requirement before analysis. Compare predicted
   retrieval against later scored events, calibration error, review workload and
   held-out delayed/transfer results. Report selection bias and uncertainty; shadow
   predictions alone cannot establish that following another schedule helps learning.
5. **Controlled activation.** After the Section D evidence review, enable a versioned
   course policy for a prospective cohort only. First activation keeps 1–60-day bounds
   and failure due the next day; does not push an already-due item into the future.
   Candidate interval advances require eligible backend-scored events. Any ordinary
   scored failure still imposes existing next-day remediation, even when excluded
   from candidate calibration. Retain the baseline
   state so switching back does not require guessing past progress.
6. **Recovery/lifecycle.** Include events/policies in archives and safe deletion.
   Rollback restores the baseline projection; unresolved observations choose the
   earlier safe due date. Never rewrite historical test results to fit the algorithm.

## Acceptance and release gates

- Duplicate/concurrent submission records one observation and one scheduler update.
- Baseline replay matches existing due dates; early/same-day/neutral activity cannot
  extend a candidate interval or change mastery. Active tests cannot expose holdouts.
- Restart, archive round trip, deleted courses and policy rollback preserve history.
- Manual shadow testing shows unchanged review queues alongside clearly labelled
  recommendations. A later active-policy walkthrough verifies due dates and rollback.
- Keep the candidate in shadow if evidence is insufficient, worse, or ambiguous.
  Complete LP05 requires the evaluated activation or an explicit recorded decision
  to retain the baseline; shadow code alone is not a successful scheduler replacement.

Starting points: [progress and recall](../../backend/learning/progress.py),
[held-out evaluation](../../backend/assessment/evaluation.py),
[current defaults](../../backend/config.py).
