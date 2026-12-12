# LP01 — non-credit diagnostic probing

Prepared: 12 December 2026. Status: implemented; isolated browser check passed;
user validation pending. See the [implementation record](implementation-record.md#lp01--diagnostic-probing).
Shared delivery rules: [Round 03](README.md).

## Intended behavior

An optional **Check my starting point** action identifies which foundations need
attention before teaching the current unlocked lesson. The result changes the
explanation and suggested practice, never course order, mastery or test requirements.
This is teaching preparation, not official placement or a shortcut through a course.

Proposed first release: at most four prompts and one clarifying follow-up in one
diagnostic. Allow written reasoning, choice responses and “I don't know.” The learner
can skip or stop at any point and resume a saved session. At the limit, report what
remains uncertain rather than extending questioning indefinitely.

## Learner flow

1. Open an unlocked lesson and choose the action; show that it uses model access
   and does not award credit. Merely opening a lesson does not start paid probing.
2. Answer one prompt at a time; responses save before requesting the next turn.
3. Receive a short result: demonstrated foundations, uncertain foundations and a
   recommended explanation style, each linked to the relevant response/evidence.
4. Choose **Use this teaching focus**, resume ordinary study, or dismiss it. The
   tutor receives the bounded diagnostic summary without repeating all prompts.

## Implementation slices

1. **Contracts and storage.** Add a focused diagnostic owner under `learning/`,
   registered through `api/study.py`. Proposed tables: `diagnostic_sessions`
   (course/concept, state, limits, summary, revision) and `diagnostic_turns`
   (prompt snapshot, response, citations, request ID, status). States are preparing,
   awaiting answer, complete, stopped and failed. Keep prompt/answer snapshots stable.
2. **Generation and evidence.** Supply only the unlocked lesson's allowed evidence,
   objective and prerequisite explanations supported by that evidence. Do not fetch
   locked teaching or invent a placement syllabus. Validate cited prompts and structured
   findings; unsupported conclusions stay uncertain. Use durable jobs and normal budgets.
3. **Idempotent interaction.** Proposed endpoints: create/read a concept diagnostic,
   submit a turn response, stop/resume, and apply/dismiss its focus. A response uses
   a client-generated ID and expected revision; repeated submission does not generate
   another turn. Enforce the turn cap in application code, not solely in a prompt.
4. **Teaching integration.** Apply a versioned, bounded focus reference to tutor
   context. A diagnostic does not rewrite generated course material or mutate
   `mastered`, `introduced`, attempts, failed-question evidence or review dates.
   New scored evidence takes precedence over an optimistic diagnostic inference.
5. **UI and lifecycle.** Use a compact pane within the current lesson, with clear
   skip/stop/resume states and focus return. Archive/export the learner record;
   course deletion owns cleanup. After a lesson changes, label the older result
   historical and require an explicit rerun rather than silently reinterpreting it.

## Acceptance and regression checks

- Start, answer, refresh, resume and stop; previously saved answers remain intact.
- Repeat a response request and simulate a failed model/save: no duplicate turn,
  lost answer or invented diagnostic success.
- Attempt course/lesson ID substitution, active-test access and direct locked-lesson
  requests; reject them. Check all progress, score and recall fields before/after.
- A declaration of expertise or “skip me ahead” cannot affect unlocks. The fifth
  unanswered clarification cannot become an unbounded tutoring interview.
- Manually compare the normal explanation with an applied diagnostic focus; verify
  that citations and uncertain findings remain understandable and dismissible.

## Rollout and success signal

Ship as an optional lesson tool in Section A; existing study needs no diagnostic.
Track bounded local counts of starts/completions/skips and repeated remedial prompts,
without new telemetry. Evaluate later scored performance independently; diagnostic
completion or confidence is not evidence that learning improved.

Starting points: [tutor](../../backend/learning/tutor.py),
[workspace persistence](../../backend/learning/workspace.py),
[access policy](../../backend/policy.py).
