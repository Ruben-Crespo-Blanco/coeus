# LP03 — explicit hint ladder

Prepared: 12 December 2026. Status: implemented for tutor and open-practice
attempts; isolated browser walkthroughs passed; user validation pending.
See the [verification record](implementation-record.md).
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Make assistance deliberate and traceable during tutoring and neutral practice.
After the learner shares an attempt, **Give me a hint** supplies a small next step;
the learner can request more help or explicitly request a worked explanation.
Hints must not create another endless sequence of mandatory questions.

| Level | Help offered | Record meaning |
| --- | --- | --- |
| Clarify | Restate the task/terminology without solution information | Clarification, not a scored failure |
| 1 — attention | Point to a relevant observation or inconsistency | Assisted attempt |
| 2 — premise | Identify the relevant idea or missing assumption | More explicit assistance |
| 3 — next move | Outline one reasoning move without completing the problem | Substantial assistance |
| 4 — worked explanation | Show the solution when explicitly requested | Solution revealed; not unaided success |

The system enforces requested levels and reveal state. Whether a sentence reveals
too much is partly semantic; source checks and model review reduce that risk but
cannot prove perfect hint quality.

## Implementation slices

1. **Attempt ownership.** Associate assistance with a stable tutor exercise/turn or
   LP04 practice problem, not an entire course. Extend saved message metadata or
   introduce a small `assistance_events` table with attempt reference, requested
   and delivered level, cited response ID, reveal status and timestamp. Optional
   LP01 evidence can inform wording; it never certifies unaided success.
2. **API contract.** Add an idempotent hint request on that owned attempt. Check
   unlocked scope, absence of an active scored test, revision and pending-request
   state. A level increase requires a learner action; retries reuse the same request
   rather than advancing levels. Clarifications do not silently consume a hint rung.
3. **Generation.** Supply the actual attempt, current evidence and prior delivered
   hints. Request one bounded hint, not a full mini-lesson. For LP04, the committed
   solution stays server-side until requested reveal. Reject off-topic/source-invalid
   output, preserve prior valid hints and surface ordinary durable-job state.
4. **Tutor policy.** Store assisted/solution-revealed evidence separately from
   demonstrated unaided reasoning. The teacher may ask for a different application
   later, but cannot demand a fixed number of extra questions or change test counts.
   Scored remediation remains authoritative when it conflicts with tutor inference.
5. **UI.** Show current help level, a concise hint and optional **More help** /
   **Show worked explanation** actions. Save the draft while requesting help; keep
   hints in discussion history. Preserve “stop routine questions and suggest the
   objective test” behavior when adequate discussion evidence exists.

## Acceptance and regression checks

- A repeated hint request or resumed job produces one event and the same rung.
- Refresh preserves the attempt, current help level, solution-reveal state and draft.
- A request for level 1 cannot be treated as permission to reveal the committed
  solution. Detect malformed reveals and disclose limitations of semantic review.
- Requesting help, claiming “I did that myself,” or deleting a visible notice cannot
  rewrite the assistance record, assessed mistakes, mastery or recall dates.
- No hint endpoint works during a scored test or for another/locked concept.
- Manually try ambiguity clarification, a mistaken premise, partial progress and a
  complete worked explanation. Ensure the wording is natural and help is voluntary.

## Rollout and success signal

Deliver the tutor slice in Section A and reuse its contract for LP04. New attempts
start with no assistance; historical conversations are not retroactively labelled
unaided. Observe hint escalation and later independent performance separately.
Do not treat reaching a lower hint rung as proof of higher ability.

Starting points: [tutor](../../backend/learning/tutor.py),
[conversation UI](../../backend/static/conversation.js),
[evidence-linked gaps](../../backend/learning/progress.py).
