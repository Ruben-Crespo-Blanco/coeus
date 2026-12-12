# LP04 — richer progress-neutral practice

Prepared: 12 December 2026. Status: text/proof, code review and text-reviewed
drawing slice implemented and browser checked on 13 December; user validation
pending. **Isolated execution remains pending, so LP04 is not complete.** See the
[implementation record](implementation-record.md).
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Add practice that accepts open reasoning, proofs, code and drawings while keeping
the existing multiple-answer scored tests as the progression authority. Label this
workspace **Practice — does not award mastery**. It is separate from historical
bank practice: both are neutral, but new open problems have different interactions.

One problem is active per practice session. Before showing it, save an immutable
problem statement, source references, model solution, intended reasoning and review
rubric. The learner submits working, receives feedback/hints, and deliberately
chooses another problem or a worked explanation. Model feedback is advisory.

## Implementation slices

1. **Text and proof practice.** Add a focused practice owner and API routes, with
   `practice_sessions`, `practice_problems` and `practice_submissions`. Keep these
   separate from graded `attempts`. States are preparing, active, concluded and
   stopped. Store client IDs/revisions and commit the solution before publication.
   Validate source/scope and problem quality through existing generation machinery.
2. **Feedback and help.** Send the saved statement, learner's actual work and rubric
   for structured feedback. Distinguish answered, partly supported, uncertain and
   solution-revealed outcomes. Reuse LP03 hints. Keep the hidden solution out of
   learner payloads until explicit reveal/conclusion; snapshot revisions instead
   of silently changing a problem after a submission.
3. **Coding without execution.** Accept plain code, language and written reasoning.
   Offer review against the committed explanation, clearly labelled **Code not run**.
   Do not claim that syntax or test behavior was verified. Preserve exact submitted
   code as text; rendering never executes it.
4. **Drawing input.** Add a keyboard-accessible canvas with undo/clear and a required
   textual description alternative. Normalize uploads to bounded raster images,
   reject active formats, enforce dimension/byte limits and store them privately.
   Only a deliberately configured vision-capable route receives the image; otherwise
   retain it and offer text review. Do not silently send drawings to a different model.
5. **Isolated coding execution.** Add an optional runner adapter, initially one
   documented Python runtime in an OCI container. Require a preconfigured supported
   local container runtime; never install it automatically. Deny network, secrets,
   host mounts and privileged execution; use a read-only root, disposable workspace,
   non-root identity, resource/output/time/process limits and termination cleanup.
   Refuse execution when these controls cannot be established. Test programs are
   untrusted too. Preserve review-only practice when the runner is unavailable.
6. **Integration.** Make sessions reachable from an unlocked lesson and LP02 nodes.
   Persist drafts, submissions, feedback and reveal state. Add local attachment
   lifecycle and safe archive support; never export executable container state or
   machine paths. Explicitly exclude all practice events from mastery and recall.

## Acceptance and regression checks

- Refresh/restart before generation, after submission and after reveal; no solution
  leak, duplicate problem, lost working or duplicated model request.
- All modalities reject locked/foreign targets and active-test access. Record progress
  and due dates before/after practice; they must remain equal.
- Code-review mode never launches a process. Execution tests prove no host-file,
  environment-secret or network access and bounded termination/output; a timeout
  cannot leave a runner alive. Failure of an isolation check blocks execution.
- A drawing can be described/edited without a pointer and has a usable text fallback.
- Manually solve a problem with and without hints, revise a proof, submit code and
  restore a draft. The interface must distinguish advisory review from scored evidence.

## Rollout and success signal

Section B delivers text/proofs, code review and drawing. The isolated runner is a
separate Section C slice dependent on its own security checks and LP06 routing.
Do not mark all LP04 complete at the review-only milestone. Evaluate later transfer
on independent scored material; model praise and successful execution are not mastery.

Starting points: [generation](../../backend/generation/engine.py),
[test isolation](../../backend/policy.py), [existing attempts](../../backend/assessment/attempts.py),
[safe rendering](../../backend/static/render.js).
