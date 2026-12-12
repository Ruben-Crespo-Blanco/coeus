# Fresh tests and the practice question bank

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Requested and implemented: 11 December 2026. Done and user-accepted on 12 December 2026.
This explicit assessment change is separate from the UI-only feature groups and
supersedes the former unseen-first/repeat-after-exhaustion policy.

## Behavior

Each new scored lesson, unit, chapter, course or due-recall test generates fresh
questions. Fixed coverage, content-based question count, skill/difficulty targets,
single/multiple-answer requirements, exact-set grading and prerequisite gates stay
in effect. Independent checks reject ambiguous keys, unsupported citations,
coverage/difficulty mismatches and reused reasoning scenarios. Failed generation
issues no test and cannot substitute a previously issued question.

Updated on 12 December 2026: **Begin test** sits beneath the lesson title above the
adjustable panes. It starts an unattempted prepared test immediately, or waits and
opens automatically once preparation finishes. The saved inventory remains available
independently of recent task history. Default preparation runs ahead through the
current and next chapter without unlocking future material. See the current
[study-flow behavior and validation](smooth-study-flow.md).

Generation runs as a durable background task, minimized by default. The task does
not activate a test unless the learner has requested Begin test. Refreshing an active
attempt restores that exact test and draft. A consumed preparation cannot issue
another test. Checked concepts are retained when resuming interrupted cumulative
preparation. Fresh generation uses provider access and existing spending limits.

Freshness disagreement now triggers one automatic targeted replacement round per
run. Valid questions stay unchanged and the whole merged bank is checked blindly
again. Persistent rejection saves the candidate and rejected IDs privately. Durable jobs
now recover automatically; the learner no longer needs to resume ordinary model
quality failures. Validation rules remain enforced. Diagnostics
identify each question and whether novelty, key, ambiguity, objective, skill or
difficulty failed. Historical facts and objectives may repeat; the reasoning task
must be new. A new narrator or presentation setting is insufficient.

On 11 December, generation `ca9d9573a6c349adbd22c89d8d10e961` was inspected
read-only: all three keys and coverage flags matched, while all three novelty flags
were false. The author had paraphrased the original scenarios. The pre-fix job can
be resumed after restarting the backend; its rejected draft is regenerated under
the stronger instructions. New failures retain valid draft questions for targeted
resumption. No paid calls or learner-data modifications were made to diagnose it.

**Practice question bank** appears in the course actions. Choose a lesson to take a
practice check from its previously issued questions. Issued questions enter the bank
even if the learner subsequently leaves the test. The bank includes compatible old
attempt history. Unissued generated questions, confirmed retired items, and held-out
evaluation forms are excluded. The initial lesson authoring bank is a private coverage
blueprint, not a set of previously seen questions.

Practice requires no model call. Feedback identifies correct, missed and wrong choices.
Practice cannot change mastery, unlocks, recall timing, remediation or assessed learning
gaps. Both modes hide study materials, notes, PDFs and the tutor during the attempt.
Previously saved attempts, keys, scores and learner progress remain intact.

## Manual checks

- [x] Open a generated lesson and request a test. Study remains available while new
  questions are prepared; task details remain collapsed.
- [x] Start the ready test. All study panes and the practice bank become unavailable.
  Refresh and confirm the same questions and saved choices return.
- [x] Finish or leave it, request another test, and confirm the new scenarios differ.
  Passing retains normal mastery and prerequisite behavior.
- [x] Open **Practice question bank**. Confirm the lesson count includes questions
  from the earlier issued tests; select **Practice this lesson**.
- [x] Submit a perfect practice result, then an incorrect one. Confirm neither changes
  mastery, next recall date, remediation or learning gaps. Feedback says practice only.
- [x] Use a course with no issued tests: the bank explains it is empty, without a model call.
- [x] Cancel preparation and confirm it stays cancelled. Interrupt the server and
  restart; confirm unfinished preparation continues automatically and
  checked earlier concepts are retained. No partial test can be started.
- [x] If novelty or another independent check still fails after the first repair,
  confirm automatic recovery replaces only rejected questions while earlier accepted
  banks remain intact. Learner status shows progress, not validator fields or model errors.
- [x] Fail generation using an invalid provider configuration or a spending limit.
  Confirm there is no fallback test or smaller passing requirement. Restore access
  and select Continue saved preparation; it uses the current connection settings.
- [x] Confirm existing historical attempts remain readable and legacy questions become
  available for practice; held-out evaluation forms do not appear in the practice bank.

Automated verification uses synthetic providers and does not spend API credits.
Browser/manual live-provider acceptance is not claimed by implementation status.

Automated result: 149 backend tests and 48 frontend checks passed. Subsequent
cache-rejection hardening passed 20 targeted assessment/recovery checks, including
preservation of earlier accepted banks. Lint, formatting and JavaScript syntax checks
passed. These automated results predate the user's acceptance on 12 December 2026.

Fresh-test novelty-recovery follow-up: the full backend suite passed with 151 tests,
including targeted replacement, persistent rejection/resumption, unchanged prior
accepted banks, and private draft Trash/restore/purge coverage. Lint and formatting
passed. The user accepted the feature on 12 December 2026; the agent used synthetic providers.


## Automatic preparation recovery (11 December 2026)

Generation `b6b2af6bde66489fbf83594c32faede7` was inspected read-only. q1 failed
novelty, q2 failed difficulty and novelty, and q3 had an author/verifier key conflict.
The previous replacement workflow supplied generic instructions rather than these
specific reasons. Repairs now receive failed-check names, previous rejected prompts,
and fixed targets, one question per call. Verifier keys are never sent to the author.
Partial repairs and valid questions are checkpointed independently.

Durable jobs keep recoverable quality, formatting and temporary service errors in
`retrying`, with persisted backoff (5, 15, 45, 120, then 300 seconds). No learner action
is required between recovery cycles. The worker serves other tasks while waiting;
refresh/restart retains retry timing. Active tests suspend generation, and Cancel
remains final. The latest pre-upgrade failed test request is adopted automatically
on startup; older failed requests are not replayed. Referenced pre-upgrade audit
reasons can be recovered for that exact preparation.

To limit repeated billable requests, the default is six unsuccessful preparation
cycles per task per 24-hour recovery window. Further automatic attempts wait until
the next window, with the time displayed. A cycle can include multiple author/solver
calls. This is a request-rate safeguard, not a monetary ceiling. Existing token and
estimated-spending caps still apply before every provider request. Unknown usage
blocks further capped calls. **Try now** is an explicit optional attempt during backoff;
Cancel stops future calls. Recovery uses the selected provider/model, without silently
switching services or sending content elsewhere.

Credentials, provider balance, usage allowance, source access or unsupported context
capacity produce a saved `blocked` task with an actionable message, rather than an
endless retry. **Continue saved preparation** uses current connection settings.
Technical model diagnostics are available only in the expandable Development
diagnostics control or the test-locked diagnostics API. The learner-facing view
keeps tasks minimized and states what is happening without presenting validation
fields as work the learner must do.

This workflow does not promise that an unavailable service or an incapable model
will eventually produce a valid test. It keeps recovery internal and progress safe;
it never substitutes old questions or lowers requirements to manufacture success.
The user accepted the feature on 12 December 2026; automated checks used synthetic providers.


Automatic-recovery verification: the full backend suite passed (159 tests), and
51 frontend checks passed. Enabled-recovery checks cover repeated quality failure,
slot feedback and preserved valid questions, transient service failures, usage
blocking, retry budgets, cancellation, persisted timing and legacy restart adoption.
The existing single-run failure-contract tests explicitly disable automatic recovery
to inspect individual attempts. Production recovery remains enabled by default.
The user accepted the feature on 12 December 2026; the agent made no paid calls.
