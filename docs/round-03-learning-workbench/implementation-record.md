# Round 03 implementation and browser verification

Started: 12 December 2026. **The full round remains in progress.** Features are
implemented one at a time, with a learner-perspective browser check before proceeding.
Earlier acceptance does not mark new Round 03 features user-accepted.

| Plan | Implementation | Rendered learner check | User acceptance |
| --- | --- | --- | --- |
| LP01 diagnostic probing | Implemented | Passed isolated browser walkthrough | Pending |
| LP02 explanatory connections | Backend foundation in progress; learner UI and dedicated tests remain | Pending | Pending |
| LP03 hint ladder | Not started | Pending | Pending |
| LP04 richer neutral practice | Not started | Pending | Pending |
| LP05 recall scheduling | Not started; activation requires the planned evaluation | Pending | Pending |
| LP06 model routing/context | Not started | Pending | Pending |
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

## LP02 — explanatory connections (in progress)

Added the initial cited-relation backend, explicit generation/read/visibility APIs,
independent checking, evidence revision checks, report integration and schema-8
archive support. The learner-facing map, dedicated connection tests and browser
walkthrough are still pending. This foundation does not complete LP02.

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
