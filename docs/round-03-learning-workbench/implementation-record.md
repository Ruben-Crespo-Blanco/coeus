# Round 03 implementation and browser verification

Started: 12 December 2026. **The full round remains in progress.** Features are
implemented one at a time, with a learner-perspective browser check before proceeding.
Earlier acceptance does not mark new Round 03 features user-accepted.

| Plan | Implementation | Rendered learner check | User acceptance |
| --- | --- | --- | --- |
| LP01 diagnostic probing | Implemented | Passed isolated browser walkthrough | Pending |
| LP02 explanatory connections | Implemented | Passed isolated browser walkthrough | Pending |
| LP03 hint ladder | Implemented for tutor and practice attempts | Passed isolated browser walkthroughs | Pending |
| LP04 richer neutral practice | Text/proof, code review and drawing slice implemented; isolated execution remains | Review/drawing slice passed; execution pending | Pending |
| LP05 recall scheduling | Not started; activation requires the planned evaluation | Pending | Pending |
| LP06 model routing/context | Implemented | Passed isolated browser walkthrough | Pending |
| LP07 figures/demonstrations | Not started | Pending | Pending |
| LP08 browser regressions/distribution | Synthetic browser fixture foundation added; runner and packaging remain | Partial foundation check only | Pending |

## LP01 — diagnostic probing

The current lesson's **Check my starting point — optional** disclosure loads saved
state without model generation. The explicit start action prepares up to four main
prompts and one clarifying follow-up, or finishes sooner. At the hard limit the
generation schema accepts a summary only. Written reasoning, optional choices and
I don't know/skip responses save before the next request. Stop/resume retains the
same unanswered prompt; retries identify already-saved responses before revision
checks. The browser also retains unsent diagnostic drafts on this device.

Findings carry response IDs and citations. **Use this teaching focus** applies an
advisory summary to tutor context; Dismiss removes that focus. It cannot grant
credit, change the course, erase scored mistakes or alter recall. Changed lesson
evidence marks the result historical and prevents applying it. Models still make
interpretive judgments; citations and response references do not prove their truth.

Schema version 7 adds diagnostic sessions/turns with cascading course deletion,
pre-upgrade snapshots and archive compatibility for older schemas. Archive checks
validate response references, turn counts and course ownership. Imported preparing
diagnostics become stopped, requiring explicit continuation. Failed or blocked
preparation remains recoverable through the normal durable task mechanism.

### Agent verification — 12 December 2026

- 177 backend tests and 69 frontend checks passed; Python lint/format and JavaScript
  syntax checks passed. New tests cover limits, source changes, invalid findings,
  response idempotence, focus application, unchanged progress, active-test/locked
  access, restart, archive restore and migration snapshots.
- Browser walkthrough used a separate synthetic Mechanics profile, two-page retained
  PDF and a deterministic diagnostic provider. Live provider generation is blocked
  by the fixture. The browser was approximately 782×782 CSS pixels.
- Confirmed explicit start; choice/reasoning draft recovery after refresh; saved
  first answer; stop/resume of the same second prompt; skip; cited summary; apply
  and dismiss; supporting-response navigation; keyboard focus return; and study
  isolation when a scored test starts. The sidebar remained at 0/2 completed with
  Acceleration locked. The checked flow produced no browser console errors.
- Corrected focus loss after replacing diagnostic controls during the walkthrough.
  No paid API calls, actual learner profiles or real credentials were used.
- Live model quality, additional browsers, touch and assistive-technology output
  remain user-validation items. The fixture is a reusable test foundation, not
  completion of LP08's browser runner or distribution work.

### Manual user checklist

- [ ] Open a lesson, expand the optional tool and verify no diagnostic starts until
  requested. Answer using choices and written reasoning; refresh and continue.
- [ ] Stop, resume and skip a prompt. Saved responses remain and the interaction ends
  with a bounded summary rather than indefinite questioning.
- [ ] Follow citations/supporting responses, apply the focus and ask the teacher for
  an explanation. Dismiss the focus and verify the ordinary tutor still works.
- [ ] Test connection interruption, resume, large reading preferences, keyboard input
  and a narrow pane. Confirm progress/recall/locked content do not change.
- [ ] Start a scored test: diagnostic UI and APIs must be unavailable during it.

## LP02 — explanatory connections

Added the initial cited-relation backend, explicit generation/read/visibility APIs,
independent checking, evidence revision checks, report integration and schema-8
archive support. The learner-facing list and bounded SVG map support current/all
accessible courses, current-lesson focus, explicit two-to-ten-lesson batches,
independent lesson/relationship pagination, selection, zoom/reset, citations,
notebook quotation, reports and dismiss/restore. Local preferences contain IDs and
camera/selection state, not lesson bodies. These links never define prerequisites.

### Agent verification — 12 December 2026

- Seven new backend tests cover explicit generation, replay, independent rejection,
  endpoint validation, stale evidence, active-test denial, Trash, cross-course
  cascading purge, archive restart/legacy/missing references, pagination and report
  correction without changing progress. The connections/diagnostics/notebook suite
  passed 17 tests. All 70 frontend checks passed, including map test isolation.
- The rendered walkthrough used the synthetic Mechanics/Dynamics profile at
  localhost:8768. Confirmed explicit cross-course build, selection by keyboard,
  zoom and selection recovery after refresh, cited source opening, notebook
  insertion, dismissal/restoration and correct cross-course lesson navigation.
  Starting a test hid the map and its opener. Progress remained 0/2; console errors
  were empty. No paid calls, credentials or actual learner records were used.
- Narrow workspace layout was checked at approximately 782 CSS pixels; the map
  scrolls horizontally while the ordinary list provides full actions. Semantic
  relationship quality with live providers and assistive-technology output remain
  user-validation items. Independent model checking is not a truth guarantee.

### Manual user checklist

- [ ] Open Concept connections in a course; inspect without generating. Switch to
  Accessible courses, select two or more lessons and explicitly build a batch.
- [ ] Follow citations and both lesson links; quote a relation into the notebook.
- [ ] Dismiss/restore, focus the current lesson and navigate pages where available.
- [ ] Refresh after selecting/zooming, use keyboard controls and a narrow window.
- [ ] Confirm locked concepts stay absent and starting a test hides study tools.

## LP03 — explicit hint ladder

Each answered learner message is a stable reasoning attempt. Its optional help
disclosure offers clarification, three deliberate hint rungs, and an explicitly
requested worked explanation. Requests save before generation, use revision/client
IDs and independently check the requested rung and unrequested solution disclosure.
Completed help is a cited discussion message linked to its attempt. The teacher
receives separate assistance records; help never writes scored progress or recall.
No assistance record claims that historical conversations were unaided.

Schema 9 preserves help level, reveal state, response ID and audit through restart
and archive restore. Unfinished imported help stops pending explicit continuation.
Retries retain the same event/rung, and replay after publication reuses its response.
Drafts save before requests; older attempts and help can be reached from the history.

### Agent verification — 12 December 2026

- The full backend suite passed 190 tests; two subsequent recovery cases also
  passed (eight assistance cases total). All 72 frontend checks passed. Coverage
  includes idempotence, level/reveal rejection, independent-review failure, resume,
  locked/foreign attempts, stale evidence, test denial, restart/archive, cascading
  cleanup, false unaided claims, draft retention and older-message navigation.
- The synthetic Dynamics walkthrough at localhost:8769 checked clarification,
  keyboard-requested first hint, two explicit escalations, explicit solution reveal,
  cited saved responses, draft retention and refresh, return-to-attempt focus and
  scored-test isolation. Progress stayed 0/2 with the next lesson locked; console
  errors were empty. No paid calls or actual learner records were used.
- Semantic hint quality and live provider behavior remain user-validation items.
  An independent model review cannot guarantee a hint never reveals too much.
  LP04's problem integration was subsequently checked in its own walkthrough below.

### Manual user checklist

- [ ] Share reasoning in the teacher discussion, then expand Help with this attempt.
- [ ] Request clarification and verify no hint rung is consumed. Ask for a hint and
  use More help deliberately; earlier cited help stays in the discussion.
- [ ] Keep an unsent follow-up while requesting help; refresh and recover it.
- [ ] Explicitly request a worked explanation. Confirm the solution-revealed label
  remains after refresh and cannot be removed by claiming independent success.
- [ ] Follow saved-help/attempt links, including older discussion, and start a test.
  Study assistance should be unavailable until leaving or finishing the test.

## LP04 — open practice milestone (not full plan completion)

Implemented on 13 December 2026: immutable source-backed problems, committed private
solutions/rubrics, draft recovery, exact submitted snapshots and independently
checked advisory feedback for text, proofs, code review and drawing descriptions.
Practice can be opened from lessons and connection nodes; saved session history
keeps old problems accessible. Opening the workspace has no generation side effect.
Stop/resume retains working, and explicit conclusion reveals the committed solution.

Practice reuses LP03's hint/review contracts, records each explicit rung and reveal,
and withholds the committed solution from learner responses until reveal/conclusion.
Code remains plain text and is visibly labelled **Code not run**. Drawing supports
pointer lines, keyboard cursor/coordinate lines, Undo/Clear and a required textual
description alternative. PNG/JPEG input is bounded, normalized and stripped of
metadata. No raster is sent to the model: current review uses the description only.

Schema 10 adds separate practice sessions, problems, submissions and help records.
Archives validate modality, response state, audits, ownership and normalized images;
unfinished imported sessions stop for explicit continuation. Practice never writes
graded attempts, mastery, failed items, course order or recall dates.

### Agent verification — 13 December 2026

- Nine practice cases and eight shared-assistance cases passed after the final
  media/schema changes. Earlier combined practice/assistance/connections/notebook
  regressions passed 28 cases; all 75 frontend checks passed, including explicit
  opening, draft flush, test isolation and a causal Undo/raster-decoding regression.
- The existing synthetic Dynamics profile upgraded from schema 9 with a safety
  snapshot, keeping its tutor/history records. The browser walkthrough checked
  text work and refresh, hints and explicit reveal, two proof revisions preserved
  separately, exact code rendered as inert text, keyboard/coordinate drawing,
  Undo/Clear, stop/resume, saved image/description after refresh and test isolation.
  Progress remained 0/2 with the next lesson locked; console errors were empty.
- Found and fixed a race where a line immediately following Undo could replace the
  restored raster with a temporary blank canvas. The regression and repeated
  browser save/refresh checks preserve both the restored and new marks.
- Checked at approximately 782 CSS pixels using the in-app browser. Upload format,
  EXIF removal, rotation, size/pixel bounds and archive image round trips have backend
  coverage; the native file chooser, pointer/touch drawing, live feedback quality
  and assistive-technology output remain manual validation items.
- **Not completed:** LP04's optional isolated execution adapter, isolation tests and
  execution browser flow. Those remain the Section C slice after LP06 routing.
  This milestone does not claim code execution, vision inspection or full LP04 delivery.

### Manual user checklist

- [ ] Open practice from a lesson; opening alone should not generate a problem.
- [ ] Prepare text/proof problems, write/revise working and request feedback. Refresh
  and return to earlier saved attempts; none should change progress or recall.
- [ ] Request hints deliberately and reveal a worked explanation; confirm the saved
  solution/reveal labels remain. Try Stop/Resume and finish explicitly.
- [ ] Submit code and verify exact text is retained with a Code not run notice.
- [ ] Draw with pointer/keyboard, Undo/Clear and immediately add another line; save
  and refresh. Upload a bounded PNG/JPEG or supply only a textual description.
- [ ] Confirm drawing review states its text-only scope and scored tests hide and
  deny all practice capabilities.

## LP06 — task model routes, shared allowances and request context

Implemented on 13 December 2026: five application-owned roles (planning, tutoring,
authoring, independent checking and visuals), explicit diagnostic/practice aliases,
versioned inherit/override settings and admitted route snapshots. Existing work keeps
its saved routes through ordinary resume; **Resume with current model settings**
explicitly increments the route revision. Effective model/endpoint/schema/prompt
identities govern reuse. Author keys/explanations remain absent from blind checks.

Role keys use the existing OS credential boundary and exact compatible-endpoint
identity. Role preferences and shared allowance settings stay local across learning
archive restores; credentials are never exported. Schema 11 adds request manifests
and route provenance on usage rows. Manifests record actual source IDs/pages, lesson
section indexes, supplied discussion IDs, summary version and omitted older history,
with explicitly approximate token/reserve counts. They contain no raw prompts or
model reasoning. Private generation inspection withholds source/page/history details.

Connection-specific accounting remains; optional shared token/spending limits cover
all roles and checks. Shared spending requires configured connection prices in the
shared currency. Unknown usage blocks further capped requests. Model selection,
saving and inspection do not probe a model; route checks are explicit small requests.
The current transport does not declare vision input capability; drawings remain
local/text-reviewed, and LP07 uses its specified manual snapshot/crop fallback.

### Agent verification — 13 December 2026

- The full backend suite passed 207 tests. Seven targeted routing/context/budget
  cases passed after the final source-page correction (one additional privacy case);
  all 78 frontend checks passed. Python lint/format and JavaScript syntax checks pass.
- Tests cover author/check routing and blind input, ordinary versus explicit resume,
  source/history manifests, locked/test denial, endpoint-bound secrets, archive
  round trips, shared limits across connections, unknown usage, required prices and
  usage provenance. Cached lessons still open without resolving model credentials.
- Synthetic browser walkthrough used the existing upgraded Dynamics profile. It
  checked optional settings, explicit override and inherited-route check, unavailable
  route without fallback, ordinary resume retaining that route, explicit reroute to
  a working model, private task inspection, teacher source navigation and shared
  allowance denial across two model routes without increasing request counts.
  Restored inheritance and cleared the synthetic cap afterward. Progress stayed 0/2.
- Fixed a restart regression caused by eager credential resolution for cached
  content, a missing frontend dependency on the explicit reroute control, and page
  metadata mapping for the stored source-page dictionary. Added regression checks.
- No paid services, actual learner profiles or actual credentials were used. The
  fixture's deterministic token counts exercise accounting behavior and are not
  vendor billing measurements. No unexpected browser JavaScript errors were observed.
  Live model/endpoint compatibility, price accuracy and assistive-technology output
  remain user-validation items; role choice does not prove learning or cost benefits.

### Manual user checklist

- [ ] In Settings → Connection, expand Models by task and load settings. Configure
  an override; saving must not make a model request. Check a saved route explicitly.
- [ ] Start work, change the role setting and resume normally. The task must retain
  its admitted route. Use the explicitly labelled current-settings action to change it.
- [ ] Inspect a teacher request and open its source page. Inspect private generation:
  no prompts, answer keys, worked solutions or private teaching should appear.
- [ ] Set optional shared limits under Usage. Try another role/model and verify the
  limit applies there too. Configure prices/currency before a shared spending cap.
- [ ] Remove a route's key or use an unavailable model; confirm it waits for repair
  without silently switching providers. Restore inheritance and reopen saved content.
- [ ] Start a scored test and confirm settings/context inspection are unavailable.

## Reusable browser fixture foundation

`tests/browser_fixture.py` supplies a temporary application with injected provider,
in-memory credential store, retained PDF, long conversation and notebook. It refuses
an existing unmarked learning profile and real provider transport. The fixture
directory must be explicitly selected and named `.browser-*`; those disposable
profiles are Git-ignored. Production data is never the default fixture location.

Example developer launch from the repository root:

```powershell
$env:COEUS_BROWSER_FIXTURE_DIR = Join-Path (Get-Location).Path '.browser-check'
.venv/Scripts/python.exe -m uvicorn tests.browser_fixture:fixture_from_environment --factory --host 127.0.0.1 --port 8767
```

This command requires the development test dependencies. Do not treat successful
synthetic runs as evidence of live provider quality or real spending behavior.
