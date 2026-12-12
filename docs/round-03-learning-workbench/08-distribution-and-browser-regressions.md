# LP08 — packaged installation and real-browser regressions

Prepared: 12 December 2026. Status: planned, not implemented.
Shared delivery rules: [Round 03](README.md).

## Intended behavior

A new user can launch Coeus without installing Python, and delivered UI changes
are checked in a real rendering engine. Preserve the existing local server/browser
architecture; a new desktop UI framework is unnecessary for this first release.
This plan has two tracks: browser coverage first, packaging after the feature slices.

## Track A — browser regressions, Section A

1. **Isolated application fixture.** Add a reusable test server with a temporary
   data profile, injected deterministic providers/research and an in-memory credential
   backend. Seed courses, long conversations, multi-page retained PDFs, notes and
   queued/failing/completing jobs. Refuse production profile paths and outbound paid
   inference; fixture setup should fail if a real provider transport is invoked.
2. **Browser runner.** Use Playwright Test as a development-only dependency, with
   checked-in configuration, lockfile and fixtures. Start with Chromium and Firefox;
   run sequentially against an isolated profile unless a test has its own server.
   Keep the existing fast JavaScript harness for logic, not as evidence of layout.
3. **Causal regressions.** Cover saved-course continuation, connected outline after
   refresh, teacher wheel/keyboard scrolling, editor reachability, new-reply position,
   sticky-toolbar overlap, notebook save/conflict/undo, source page/back history,
   visual focus return, one-action test entry and test refresh/submission isolation.
   Every new LP feature adds its learner workflow to this fixture set.
4. **Assertions and diagnostics.** Assert visible geometry, scroll offsets, focus,
   clickability and request outcomes. CSS classes or DOM presence alone cannot prove
   usability. Use retrying state assertions instead of arbitrary sleeps; capture
   traces/screenshots on failure. Sanitized synthetic artifacts only, never credentials
   or actual course content. [Assertion reference](https://playwright.dev/docs/test-assertions).
5. **Viewport/accessibility matrix.** Proposed viewports: 1440×900, 1024×768 and
   390×844, plus dark theme and 200% zoom checks for key flows. Include keyboard
   alternatives and a short manual screen-reader/native-PDF/touch checklist. Automated
   screenshots and engine coverage do not establish assistive-technology support.

### Track A acceptance

The original teacher clipping and detached-outline failures are reproducible with
the corresponding fix removed, and pass with it restored. A deliberately broken
fixture detects accidental live inference. Active tests make every study capability
unavailable through keyboard, direct URLs and the UI. Document one command to run
the suite and how to inspect a failure without rebuilding test infrastructure.

## Track B — local distribution, Section D

1. **Build prototype.** Package the current launcher/server using PyInstaller in
   one-folder mode first. Bundle static assets, PDF native binaries and credential
   backend dependencies. Pin a reviewed build dependency set. Put build configuration
   in a tracked file/path despite the existing `*.spec` ignore rule; do not commit
   build output. Native builds must be produced on the target OS.
   [Packaging model](https://pyinstaller.org/en/stable/operating-mode.html).
2. **Runtime paths.** Separate immutable bundled assets from writable learning data.
   Default packaged Windows data to `%LOCALAPPDATA%/Coeus`; preserve explicit data-dir
   selection and offer an existing-profile picker without moving/deleting its data.
   Never write learning state into a temporary extraction or installation folder.
3. **Launch/lifecycle.** Reuse loopback-only binding, health/profile discovery,
   readiness checks and single-profile locking. Open the user's normal browser.
   Provide clear status and a graceful local shutdown action; a failed health check
   must not open another app's port. No key is placed in command-line arguments.
4. **Release artifact.** Start with a Windows x64 portable bundle; add an installer
   only after upgrade/uninstall tests. Include dependency/license inventory, version,
   checksums, build provenance and signing status. Do not claim a signed or trusted
   publisher until signing exists. Publishing/signing infrastructure is a separate
   release action, not implied by producing a reviewable bundle.
5. **Upgrade and rollback.** Retain existing migration snapshots and learning archives.
   Close the old server before replacement; preserve data/credentials across upgrade
   and uninstall. Document rollback using a compatible snapshot and separate profile.
   No silent self-update, automatic package installation or destructive migration.
6. **Clean-machine validation.** Test an artifact outside the checkout with no Python,
   non-admin Windows, Unicode/spaced paths, offline startup, missing keyring access,
   occupied ports, existing profiles and interrupted startup. Run the same browser
   suite against the packaged server. Smoke-test source PDF/image dependencies too.

## Completion and expansion

Track A completion is a foundation milestone, not completion of packaging. LP08 is
done when a clean-machine package passes the learner flows and the user walkthrough
is recorded. Additional OS packages follow only after equivalent native build and
runtime checks; do not label them supported from source-only success.

Starting points: [launcher](../../launcher.py), [HTTP/static ownership](../../backend/api/http.py),
[profile locking/logging](../../backend/runtime.py),
[frontend harness](../../tests/frontend_workspace.test.cjs).
