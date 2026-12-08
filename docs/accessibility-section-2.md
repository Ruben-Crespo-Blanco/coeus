# Section 2 accessibility validation record

Status: implementation and simulated frontend checks complete; rendered browser
and screen-reader validation pending. No WCAG conformance claim is made.

## Implemented

- Skip link to a named learning workspace; native headings, labels, fieldsets,
  buttons, details, and modal dialogs remain the main controls.
- Focus moves into settings, back to dialog openers, to source context and back to
  the citation button, and to test/result headings after transitions. Restored
  reading position uses container focus to preserve its internal scroll position.
- The dashboard is hidden and inert during a test, together with all study panels.
  Live-test reporting exposes only its issue form; verification and evidence APIs
  retain the server's study lock.
- A saved-reply announcement replaces token-by-token live-region announcements.
  The transcript remains readable as a named log without rereading its whole
  history whenever it is restored. Provisional streaming text remains visible.
- Stronger muted/danger text contrast and readable locked-topic titles; existing
  focus outlines remain. Small-screen dialog/control layout and minimum button
  sizes are improved. Programmatic scrolling respects reduced-motion preference.

## Automated and source-level checks

The frontend harness exercises initialization, settings focus and restoration,
test/result focus, reading recovery without resetting the panel, hidden/inert
study panels, and live-test reporting without invoking verification. It simulates
DOM behavior; it cannot establish actual browser layout, accessibility tree output,
native dialog behavior, keyboard order, or screen-reader usability.

Calculated sRGB contrast ratios from CSS color tokens (not rendered screenshots):

| Text / background | Ratio |
| --- | ---: |
| Light body / page | 11.21:1 |
| Light muted / panel | 6.19:1 |
| Light muted / alternate surface | 5.37:1 |
| Light sage / panel | 6.24:1 |
| Light indigo / panel | 6.14:1 |
| Light copper / panel | 5.46:1 |
| Dark body / panel | 11.93:1 |
| Dark muted / alternate surface | 6.30:1 |
| Dark sage / panel | 8.05:1 |
| Dark indigo / panel | 8.83:1 |
| Dark copper / panel | 7.94:1 |
| Light danger / panel | 6.71:1 |
| Dark danger / panel | 8.32:1 |

These calculations do not cover every state, opacity, disabled control, asset,
browser rendering effect, or user override. Verify focus visibility and text in
actual rendered themes as part of the manual checklist.

## Browser check attempt

Automatic approval review rejected activating/reading the existing Firefox window
because it contained an unrelated site, outside the local review target. A safer
attempt to create a dedicated local-app tab failed because the browser access
host was unavailable. No existing browser content was inspected or modified.
An isolated synthetic-data server used for that attempt was stopped afterward;
no paid model calls or learner data were used for the test profile.

After the user authorized a dedicated Firefox tab, the browser tool stopped
Computer Use because URL-policy enforcement is unsupported for the current
Windows browser. No further UI actions were attempted. The isolated test server
was stopped again. This is an environment limitation, not a missing user approval.

Outstanding: rendered keyboard navigation, native focus/dialog behavior, screen
reader output, zoom/reflow, and supported-browser checks. Use
[the Section 2 checklist](implementation-sections.md#section-2-manual-validation)
and record completed browser/assistive-technology checks below before marking
F06 manually accepted.

| Browser / version | Viewport / zoom | Assistive technology | Result |
| --- | --- | --- | --- |
| Pending | Pending | Pending | Not yet verified |
