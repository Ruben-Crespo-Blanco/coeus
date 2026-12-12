# User-requested illustration and tutor follow-ups

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Implemented: 10 December 2026. **Status: automated checks pass; done and user-accepted on 12 December 2026.** This maintenance/capability work was explicitly requested after Group 1.
Round 02 group completion is tracked separately. UI05/UI08 retain their
deferred/rejected decisions.

## Illustration legibility

- Relationship maps use wrapping concept cards and named directional links instead
  of tiny fixed-size SVG rectangles with overlapping labels/edges. Existing saved
  diagrams use the new renderer without another model call.
- Charts have numeric ticks, grid lines, full wrapping axis labels, point details
  and exact-value tables. A scrollable canvas keeps text readable in narrow panes.
- Existing simulations that contain a static point dataset show that data directly;
  an identity slider no longer replaces those source measurements.
- New generation requires a purpose, a reading guide and named diagram links.
  Static measurements belong in charts; simulations need a meaningful supported
  input/output relationship. Independent checks remain a quality screen, not proof.
- **Replace illustrations (uses API)** prepares checked alternatives. Existing
  illustrations remain published until replacement succeeds; failed/cancelled work
  can be resumed. Replacements use the selected model and ordinary usage limits.

## Explicit external tutor references

Check **Look up external references for this reply**, enter short **Public search
keywords**, then send the question. The keywords are sent to fixed English/Spanish
Wikipedia endpoints and Europe PMC's research-abstract API. There is no arbitrary
URL fetcher, provider-native browsing requirement, new search credential or full-web
search engine. Scientific abstract searches generally work best with English
keywords. The [Europe PMC API documentation](https://europepmc.org/RestfulWebService)
describes the core metadata/abstract search used here.

The checkbox resets after sending, so later messages do not silently make public
queries. Search keywords, not uploaded files or the full conversation, are sent
to these search services. Retrieved extracts join the selected model's ordinary
context; that provider receives them with the learner's question. Lookup is bounded
and timed out, sources are saved locally, and retries reuse retrieved evidence.
No live model calls or learner-topic web searches were made during implementation.

Outside evidence is labelled **External reference** in citations and **not uploaded
course content** in the reply notice. The tutor is instructed to attribute external
claims and distinguish abstracts from full-paper evidence. Quotes are checked
against stored extracts. Empty/failed lookup is disclosed; it is not represented
as a comprehensive search or permission to invent sources. Model relevance and
factual support still need learner scrutiny.

This is an explicit per-reply supplement, including for a course whose generated
lessons use uploaded-only sources. It does not change that course's lesson-source
policy. The global `COEUS_EXTERNAL_RESEARCH=false` switch still disables new lookup.
Strict progression, access gates and active-test restrictions remain in force.
External references can explain the current objective, not unlock later lessons.
No extra teaching/test is generated simply by opening the option.

Retrieved sources and request metadata live in the existing source/app-state
records and learning archives. No database or archive-format migration is needed.
Evidence cited in saved tutor replies remains accessible with the same unlocked
lesson/test/deletion guards as other source evidence.

## Replies stuck as drafts

Recent saved jobs showed completed answers already present in the transcript.
The client now marks completion only after a successful UI refresh, retries a
failed refresh on subsequent polling, and ignores stale running/draft events after
a terminal result. A provisional preview never substitutes for a validated saved
answer. Restart recovery also changes interrupted pending user messages to a
retryable state rather than leaving them indefinitely pending.

## Manual checks

Restart the backend, then hard-refresh the browser (Ctrl+F5) to load both API and
frontend changes. Existing saved replies should reappear without regeneration.

- [x] Reopen a saved illustration with long scientific labels. Check all names
  and link labels in a narrow pane and a focused wide pane; none should be clipped.
- [x] Inspect chart axis numbers, units/labels, point descriptions and exact-value
  tables. Move an actual simulation slider and verify its relationship is clear.
- [x] Use Replace illustrations on a disposable topic. Check the purpose and guide,
  source links and relationship names. A failed replacement must keep old figures.
- [x] Send a normal tutor question with lookup unchecked: no search should run.
  Then explicitly search with a short public query and inspect external labels,
  original links and quote context. The checkbox should reset after sending.
- [x] Try no-result keywords or unavailable services: the reply should disclose
  that no usable external evidence was retrieved. It must not fabricate a result.
- [x] Refresh while a reply is being prepared and reopen a previously stuck reply.
  The validated answer should load from the saved transcript. A late draft event
  must not replace it; failed transcript loading should recover on polling.
- [x] Start a test and verify teacher/source/illustration access remains unavailable.
  An external reply must not change mastery, prerequisites or historical scores.
- [x] Check light/dark, keyboard, touch, zoom and screen-reader behavior. Actual
  rendered/native-PDF/accessibility validation remains manual under the recorded
  browser-tool limitation.

Automated coverage: 137 backend tests and 45 JavaScript tests, including explicit
queued/direct lookup, configuration and prerequisite gates, mocked fixed-API
retrieval, no-result fallback, source labels, retry idempotency, checked replacement
rollback, long-label rendering, and failed/late tutor refresh recovery. Lint,
formatting and JavaScript syntax checks also pass.
