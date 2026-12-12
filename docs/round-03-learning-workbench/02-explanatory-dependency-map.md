# LP02 — explanatory dependency map

Prepared: 12 December 2026. Status: implemented; isolated browser walkthrough
passed. User validation pending. See the [verification record](implementation-record.md).
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Show how already accessible concepts relate, within and across courses, without
changing the persisted prerequisite chain. The map explains connections; it does
not determine what the learner may open or claim that a displayed concept is mastered.

First release uses existing concept IDs as nodes. Do not build an unconstrained
proposition-extraction platform. Relation types are supports, applies, contrasts
and explains. A suggested conceptual dependency is labelled explanatory, not an
authoritative progression prerequisite.

## Learner flow

1. Open **Concept connections** from a course. An ordinary accessible list works
   immediately; **Build connections** explicitly requests any model generation.
2. Filter to the current course, current concept or accessible courses. Select
   a connection to read its explanation, cited passage and uncertainty status.
3. Open an allowed lesson or add a connection to notes. Keyboard/list navigation
   provides every operation offered by the visual map.
4. Dismiss an unhelpful suggested relation or report its evidence. This does not
   erase assessment gaps, change scores or rewrite prerequisites.

## Implementation slices

1. **Read model.** Add a focused connections owner under `learning/`. Derive nodes
   from existing accessible concepts and progress metadata. A proposed GET course
   connections endpoint has no generation side effects and rechecks access for both
   endpoints of every edge, including cross-course references.
2. **Relation records.** Add `concept_connections` with stable ID, endpoint IDs,
   type, explanation, citations, proposal status, model/schema provenance and evidence
   fingerprints. Store dismissal separately from evidence. Do not persist a second
   mastery field. Initially fetch at most 50 nodes and 100 edges per page, with
   cursor navigation and no silently omitted results.
3. **Evidence-bound generation.** Propose links from bounded batches of accessible
   lesson text; independently validate identifiers, quotation provenance and relation
   claims. Reject self-links, unsupported relations and duplicate equivalents.
   Cross-course generation is explicit. Editing/deleting source material invalidates
   the dependent relation, not the underlying lesson or its assessed progress.
4. **Accessible presentation.** Start with a relation list and a bounded SVG view,
   node selection, zoom/reset and a clear legend. Use deterministic layout; cycles
   are allowed for conceptual relations and must not be presented as an invalid
   curriculum. Preserve selection/camera locally without storing lesson bodies there.
5. **Lifecycle.** Archive only stable relation records. On partial-course restore,
   remap present endpoints and quarantine/drop relations whose references cannot
   resolve; never create phantom accessible nodes. Trash hides relations; purge
   removes dependent links transactionally. Reuse existing issue-review boundaries.

## Acceptance and regression checks

- A connection between two accessible courses opens the correct lesson and quote.
- A locked, trashed or missing endpoint exposes neither teaching, map explanation
  nor cached tooltip; active tests deny map APIs as well as hiding the pane.
- Access checks precede pagination/counts so graph statistics cannot reveal hidden
  material. Dismissal and reports cannot change the prerequisite sequence.
- Duplicate generation, evidence revision and restart keep a consistent relation set.
- Manual keyboard and narrow-screen use can find/read/open the same connections as
  pointer use. A large map remains bounded and the list remains usable.

## Rollout and success signal

Deliver in Section B after the browser fixture track. LP01/LP03 results can later
link to map nodes, but are not required to construct this read model. Compare whether
learners find relevant previous explanations more easily; node/edge counts are not
learning or mastery metrics. A broader proposition graph requires a separate plan.

Starting points: [course/progress read model](../../backend/learning/progress.py),
[materials](../../backend/materials.py), [navigation](../../backend/static/navigation.js).
