# Essential feature candidates for review

Status: **All manual implementation sections and follow-ups were validated and
accepted by the user on 10 December 2026.** This includes F06's manual checklist;
browser/assistive-technology configuration details were not supplied. Historical
agent automation limitations remain documented. See the [implementation acceptance
record](implementation-sections.md) and [changelog](../../CHANGELOG.md).

Approved: F01–F12 (F03 subject to mandatory anti-gaming conditions), F14–F15,
F16A, and F17–F19. F13 is reserved for future course managers; the student editor
is not approved. Original F16 is deferred. The implementation sequence is accepted
with these scope changes.

Prepared on 8 December 2026 against the current local, single-learner prototype.
The aim is to make learning more dependable, effective, and pleasant without
turning the personal tool into an institutional platform.

## How to review

Decisions reflect the user's review and subsequent approval of multi-PDF import.
Future revisions can be recorded by ID as **Approve**, **Reject**, **Defer**, or
**Revise**, with an optional comment.
Approval applies to the bounded first version described below, not every possible
extension. Approving a feature does not approve unrelated data uploads, purchases,
or changes to the existing mastery policy.

Priority reflects the accepted planning order, not implementation completion:

- **P0:** essential before relying on Coeus for regular daily study.
- **P1:** essential to strengthen its learning loop after the basics are dependable.
- **P2:** essential for broader subject coverage, distribution, or effectiveness claims.

Effort is relative: **S** is a contained change, **M** crosses several components,
and **L** requires substantial design and validation. These are preliminary
estimates, not time estimates.

## Decision list

| ID | Priority | Effort | Proposed feature | Decision |
| --- | --- | --- | --- | --- |
| F01 | P0 | M | Resume exactly where the learner stopped | Approved |
| F02 | P0 | L | Visible, recoverable background generation | Approved |
| F03 | P0 | L | Report and correct faulty learning material | Approved with mandatory anti-gaming conditions |
| F04 | P0 | L | Question quality, coverage, and unseen retests | Approved |
| F05 | P0 | M | Backup, restore, and reversible deletion | Approved |
| F06 | P0 | M | Verified accessibility and browser usability | Approved |
| F07 | P1 | M | A clear learning dashboard and next-step explanation | Approved |
| F08 | P1 | L | Adapt difficulty and question load to demonstrated understanding | Approved |
| F09 | P1 | M | A visible, editable record of misconceptions | Approved |
| F10 | P1 | M | A review queue that explains what is due and why | Approved |
| F11 | P1 | M | Connection checks, usage visibility, and spending limits | Approved |
| F12 | P1 | M | A better evidence and contradiction viewer | Approved |
| F13 | Future | L | Versioned course editing for course managers only | Future manager-only scope; no student editor |
| F14 | P1 | M | Search, bookmarks, and a personal learning notebook | Approved |
| F15 | P2 | M | Proper mathematics, code, and table presentation | Approved |
| F16 | Deferred | L | PDF preflight, selective OCR, and figure-aware ingestion | Deferred |
| F16A | P2 | M | Multiple PDFs or a PDF folder as one course input | Approved alternative |
| F17 | P2 | M | A simple local launcher and setup check | Approved |
| F18 | P2 | L | Measure delayed recall, transfer, and study efficiency | Approved |
| F19 | P2 | L | Visual and interactive course explanations | Implemented; user-validated 10 December 2026 |

## P0: dependable daily use

### F01 — Resume exactly where the learner stopped

**Existing foundation:** lessons, conversations, tutor state, and issued tests are
saved. Unsubmitted answer choices, typed drafts, and exact reading position are
not a complete resumable study session.

**Proposed first version:** autosave chat drafts, unsubmitted test choices and
reasoning, last-open lesson, and reading position. Offer a clear Resume action on
return. Restore only the correct course, conversation, and test attempt.

**Learner benefit:** an interruption stops the session without losing thought or work.

**Acceptance check:** close and reopen the browser while halfway through a lesson
or test; the learner recovers their position and draft answers. Submitted attempts
remain immutable, and test mode still blocks study resources.

**Boundary:** no cloud synchronization. Draft recovery must not submit answers
automatically or include API credentials.

### F02 — Visible, recoverable background generation

**Existing foundation:** validated generation stages and diagnostics persist, but
generation still depends on long-running requests.

**Proposed first version:** a job panel showing planning, teaching, questions, and
verification stages; meaningful stage-based progress; safe cancellation; and a
Resume failed stage action. Deduplicate identical concurrent requests and recover
interrupted jobs after an application restart. Add response streaming to tutor
chat where the provider supports it.

**Learner benefit:** the application explains what it is doing instead of looking
frozen, and a retry does not unexpectedly repeat completed work.

**Acceptance check:** refresh during generation, restart the application, and submit
the same request from two tabs. The job remains traceable and completed stages are
reused. Streaming output is treated as provisional until validation finishes.

**Boundary:** cancellation must explain that an in-flight provider request may
already have incurred usage; do not promise a refund or invent percentage progress.

### F03 — Report and correct faulty learning material

**Existing foundation:** quote verification and a blind answer-key check reject
some errors, but learners lack an ordinary correction workflow.

**Proposed first version:** Report an issue on lesson passages, tutor replies, and
test questions, with categories such as inaccurate, ambiguous, unsupported, or too
advanced. Retain the original version, evidence, and report; offer a targeted
replacement. A report creates a review case; it does not itself quarantine a
question or change a scored attempt. Only an independently verified defect may
remove a question from future scored selection.

**Learner benefit:** the student can recover from bad material without repeatedly
failing the same questionable item or rebuilding the course.

**Acceptance check:** replace one ambiguous question, verify its new key, and show
which version appeared in earlier attempts. Prior results remain auditable.

**Mandatory anti-gaming conditions:**

1. A student report, report count, confidence claim, or tutor opinion cannot change
   answer keys, issued attempts, grading thresholds, objective coverage, scores,
   mastery, unlocks, or pending remediation. Students cannot select which scored
   question they receive next by reporting the current one.
2. Reports enter a separate review queue. Duplicate or repeated reports are linked
   to the same item/version; volume is not evidence that an item is faulty. Report
   text is untrusted data and cannot instruct a verifier to approve a correction.
3. Verification uses the recorded source and question version independently of
   the reporter's preferred answer. Inconclusive reports leave assessment state
   unchanged. A model's agreement alone cannot award credit or clear requirements.
4. Confirmed faulty items are replaced for future attempts by independently checked
   items covering the same objective and required skill, with an appropriate
   difficulty target. Reporting must not lower the test's required evidence. If
   no suitable verified replacement exists, explain that assessment is temporarily
   unavailable; never treat an empty or reduced-coverage test as a pass.
5. Active tests and historical submissions remain immutable. Reports do not reveal
   keys or explanations before submission or enable study access during test mode.
   A corrected item requires a new attempt; reports never automatically convert
   failure into success or refund a learning requirement.
6. Preserve an audit trail of reports, evidence, verification outcomes, item versions,
   and replacements. Historical regrading, if introduced later, needs a separately
   agreed policy and trusted authority rather than a student-controlled action.

**Required adversarial acceptance checks:** reporting every difficult item, repeating
false reports, inserting prompt-injection instructions, reporting during a live
test, and exhausting the reserve bank must not increase scores, unlock material,
reveal keys, clear mistakes, or bypass required objectives. Legitimate defects
must still have a visible route to a verified replacement.

**Assurance boundary:** these are required application-level invariants, not a claim
that safeguards have already been implemented or proven. The local prototype cannot
prevent its machine owner from editing its database, application code, or uploaded
sources. Tamper-resistant institutional assessment would require a separately trusted
service, authenticated roles, and protected course/assessment state. No absolute
anti-gaming guarantee against the owner of the local machine is claimed.

### F04 — Question quality, coverage, and unseen retests

**Existing foundation:** objective multi-select grading works, but small fixed
banks can reward memorizing the choices. Brief checks are also a weak basis for
strong claims about mastery.

**Proposed first version:** map each item to its learning objective and skill
(explanation, application, or transfer), detect near-duplicates and ambiguous
distractors, and generate a small reserve of independently checked alternatives.
Use unseen variants for retests and cumulative checks when available. Keep each
issued attempt fixed and its score deterministic.

**Learner benefit:** passing becomes more informative about understanding, while
the student still takes short checks rather than the whole reserve bank.

**Acceptance check:** a second attempt can use different scenarios covering the
same objective. Independently verified faulty items are excluded from new attempts;
unverified reports do not control item eligibility. Coverage is visible, and correctness
still comes from the stored key rather than conversational approval.

**Tradeoff:** extra generation and verification cost. Do not equate adding more
questions with psychometric standardization or proof of understanding.

### F05 — Backup, restore, and reversible deletion

**Existing foundation:** local persistence exists; a learner-facing recovery flow
does not.

**Proposed first version:** export a complete versioned learning archive, restore
it into a separate profile or preview before replacing data, and provide a Trash
with undo for course deletion. Include sources, course versions, conversations,
progress, and attempts. Keep a last-known-good backup before schema upgrades.

**Learner benefit:** investing months in a local library does not depend on a
single database file surviving every mistake or machine change.

**Acceptance check:** restore an archive into a clean installation and recover the
same lessons, transcripts, and progress. Failed restores leave the current library
unchanged. API keys are excluded from exports.

**Boundary:** archives contain private learning data and should be clearly labeled
as such. Use a consistent database snapshot, not an unsafe live-file copy; SQLite
provides an [online backup API](https://www.sqlite.org/backup.html).

### F06 — Verified accessibility and browser usability

**Existing foundation:** responsive layouts, keyboard-friendly native controls,
labels, themes, and reading preferences exist; its manual checklist is now accepted by the user (10 December 2026); test configuration details are not recorded.

**Proposed first version:** validate the main study flow with keyboard-only use,
screen readers, zoom/reflow, small screens, and light/dark contrast. Improve focus
restoration after dialogs, generation, panel changes, and test transitions. Make
source references and mathematical content accessible as applicable.

**Learner benefit:** customization translates into usable study rather than merely
different colors and fonts.

**Acceptance check:** complete a course import, lesson discussion, and test without
a mouse; verify no hidden panel receives focus during a test. Test major supported
browsers with actual rendered pages, not only a simulated DOM.

**Boundary:** target relevant [WCAG 2.2 AA criteria](https://www.w3.org/WAI/WCAG22/quickref/)
and record what was tested. Do not claim conformance from automated checks alone.

## P1: a stronger learning loop

### F07 — A clear learning dashboard and next-step explanation

**Existing foundation:** completion counts, due recall, test history, and a next
activity exist, but they are not a complete picture of learning.

**Proposed first version:** distinguish Unlocked, In progress, Passed, Needs review,
and Evidence still limited. Show recent evidence, unresolved gaps, and one primary
next action with a plain-language explanation. Explain locked prerequisites and
the exact passing requirement before a test.

**Learner benefit:** the student knows what to do next and can distinguish finishing
content from retaining it.

**Acceptance check:** explain why one lesson is recommended and another is locked,
and show a passed topic as due for review without revoking previously earned access.

**Boundary:** avoid unsupported mastery percentages, rankings, and engagement streaks
that imply learning quality without evidence.

### F08 — Adapt difficulty and question load to demonstrated understanding

**Existing foundation:** tutor readiness is advisory; question count primarily
uses lesson word count and progression follows a fixed sequence.

**Proposed first version:** consider objective coverage, prerequisite errors,
question complexity, and recent learner performance when choosing examples, hints,
and retrieval opportunities. Let the student request a shorter explanation, a
worked example, or a harder application without starting another lesson. Surface
when a lesson seems too fragmented or too broad.

**Learner benefit:** less repetitive questioning when understanding is strong and
more useful scaffolding when a difficulty is real.

**Acceptance check:** a strong explanation can satisfy multiple discussion criteria
without extra questions; a specific misconception produces focused practice rather
than a generic restart.

**Boundary:** no official placement assessment and no model-controlled unlocking.
Any change to scored test length or passing rules must be disclosed before an
attempt is issued and stored with that attempt.

### F09 — A visible, editable record of misconceptions

**Existing foundation:** failed answers and their reasoning are retained, and the
tutor has a compact understanding summary for each lesson.

**Proposed first version:** turn recurring errors into evidence-linked learning
gaps across related lessons. Show the student what the tutor believes they are
struggling with, why, and how to practice it. Allow a learner to flag an incorrect
inference without altering the underlying test record.

**Learner benefit:** the teacher addresses the underlying misunderstanding instead
of merely repeating the last missed question.

**Acceptance check:** connect two errors caused by the same misconception, offer
one focused practice activity, and retain the evidence that supports the inference.

**Boundary:** these are revisable teaching hypotheses, not labels about intelligence
or permanent ability. A student's correction annotates the teaching hypothesis; it
cannot erase test evidence, clear graded mistakes, or grant mastery. Resolution of
an assessed gap needs new evidence, not just model confidence or a learner flag.

### F10 — A review queue that explains what is due and why

**Existing foundation:** expanding review intervals and priority for mistakes exist.

**Proposed first version:** show due topics, pending mistakes, approximate queue
size, and the evidence behind the next interval. Offer a small review batch and
allow the learner to finish or defer the rest without losing access to new work.
Consider accuracy and response history when refining intervals, with the original
simple method retained as a fallback.

**Learner benefit:** review feels manageable and purposeful rather than an unexplained
obligation on opening the application.

**Acceptance check:** an overdue learner gets a useful first batch instead of a
wall of questions. Deferral is recorded honestly and is never counted as success.

**Boundary:** no calendar planning, notifications, daily quotas, or deadline-based
schedules; those remain outside the scope already agreed.

### F11 — Connection checks, usage visibility, and spending limits

**Existing foundation:** provider/model configuration, saved credentials, discovery,
and safe error messages exist.

**Proposed first version:** test credentials and required output capabilities before
a large import. Show provider-reported token usage per operation and course, plus
an estimated cost when a current price is configured. Let the learner set a budget
or request confirmation before an unusually costly generation. Stop subsequent
calls when the configured limit is reached.

**Learner benefit:** fewer confusing failures and fewer surprises from retries,
large sources, or independent verification calls.

**Acceptance check:** display the failed capability, distinguish actual usage from
estimated price, and prevent the next call after a limit is reached.

**Boundary:** no payment handling and no silent model/provider fallback. In-flight
requests can still incur cost, so a client-side budget is not a guaranteed provider
billing cap. Missing prices should remain unknown, not be shown as zero.

### F12 — A better evidence and contradiction viewer

**Existing foundation:** citations open extracted page text and external revision
links; quote matching verifies provenance but not whether a claim follows from it.

**Proposed first version:** retain an optional original-PDF copy, open citations at
the correct page, highlight the evidence, and distinguish uploaded material from
supplementary sources. Present conflicting claims side by side and identify what
remains uncertain. Provide an Uploaded sources only option per course.

**Learner benefit:** checking an explanation becomes a short part of learning rather
than a separate investigation.

**Acceptance check:** a lesson claim opens the precise source context, and a disputed
claim visibly shows both pieces of evidence without silently choosing one as truth.

**Tradeoff:** retaining PDF binaries increases local storage. Broader external
research should use an explicit source policy rather than an arbitrary list of links.

### F13 — Revise a course without losing its learning history

**Decision:** retain as a future course-manager feature only. Do not expose a plan
editor or structural-editing API to students in the present personal-learning app.

**Existing foundation:** a saved plan is fixed; changing its structure safely is
not yet an ordinary user action.

**Future manager scope:** an optional plan editor to rename, merge, or split
lessons, correct prerequisite ordering, add a source, and regenerate only affected
content. Preview the impact on citations, question coverage, and progress before
committing a new course version.

**Learner benefit:** a course manager can repair a poor outline while students keep
their transcripts, progress evidence, and a stable learning path.

**Acceptance check:** merge two tiny lessons while retaining their transcripts and
historical attempts. Newly added objectives are marked as untested; earlier evidence
is neither discarded nor falsely extended to new material.

**Boundary:** editing is optional, not mandatory approval of every generated lesson.
Future authorization must be enforced on the server, not just by hiding controls.
Uploading a PDF, reporting a problem, changing a local UI preference, or claiming
a role in a request does not confer course-manager privileges. Students must not
self-promote or edit the prerequisites, objective coverage, or assessment policy
that governs their own progress. Future role assignment, versioning, and permission
rules must be designed before enabling this feature. The current unauthenticated
local app must not pretend to provide that institutional role boundary.

### F14 — Search, bookmarks, and a personal learning notebook

**Existing foundation:** saved material and conversations can be reopened through
course navigation, but are not a searchable personal reference.

**Proposed first version:** search unlocked lessons, source excerpts, and previous
discussions; bookmark a passage; and write personal notes anchored to a lesson or
source. Offer an optional plain-text/Markdown notebook export with citations.

**Learner benefit:** learning produces a reusable reference, and the student can
return to their own explanations without remembering which conversation contained them.

**Acceptance check:** search for a previously discussed idea and jump to its exact
context. Notes remain clearly distinguished from generated teaching.

**Boundary:** search, notes, and exports must respect prerequisite and active-test
restrictions. No automatically generated notebook without the learner choosing it.

## P2: broader coverage and distribution

### F15 — Proper mathematics, code, and table presentation

**Existing foundation:** the frontend primarily presents plain text with citations.

**Proposed first version:** safely render mathematical notation, fenced code,
structured lists, and tables in lessons, replies, and questions. Preserve a clear
distinction between quoted source content and generated explanations.

**Learner benefit:** technical subjects become understandable without mentally
decoding raw formatting syntax.

**Acceptance check:** display a fraction, a multiline equation, a code example, and
a comparison table on desktop and a small screen; provide accessible alternatives
where visual notation alone is insufficient.

**Boundary:** sanitize all model-provided markup. Executing code, accepting arbitrary
HTML, or adding a programming sandbox is separate scope.

### F16 — PDF preflight, selective OCR, and figure-aware ingestion

**Decision:** deferred. The original feature is not in the approved implementation
scope. F16A below is the approved narrower import alternative.

**Existing foundation:** text PDFs are supported, and wholly unreadable sources are
rejected. Diagrams, scans, and equation layout are not interpreted reliably.

**Proposed first version:** show an extraction preview before expensive generation,
flag empty or suspicious pages, and let the learner exclude irrelevant sections.
Then add opt-in OCR and figure captions/interpretation with page provenance and
clear uncertainty labels.

**Learner benefit:** the learner discovers missing or mangled material before
investing time in an incomplete course.

**Acceptance check:** identify the scanned or figure-dependent pages in a mixed
PDF and show what will actually be available to the teacher.

**Tradeoff:** OCR and image interpretation add installation requirements, processing,
and possibly provider cost. Any external document/image transfer must be explicit.

### F16A — Multiple PDFs or a PDF folder as one course input

**Decision:** approved following clarification. This does not approve OCR or figure
interpretation.

**Existing foundation:** one text-based PDF can create a course.

**Approved first version:** allow selection of several PDFs, or a folder of PDFs,
to form one course with a shared learning goal. Offer multi-file selection as a
fallback where folder selection is unsupported. Show a manifest with selected file
names, duplicates, validation failures, and aggregate size before generation. The
learner can remove unwanted files from that import.

**Learner benefit:** a course can draw on multiple chapters, papers, or handouts
without manually merging documents or creating disconnected courses.

**Acceptance checks:**

- Every selected PDF has a stable source identity; each citation identifies both
  its document and original page number, including when files share a name.
- The plan can combine related material across files while retaining provenance
  and surfacing conflicting evidence rather than silently dropping a source.
- Duplicate PDFs are detected. Unreadable PDFs, per-file limits, and aggregate
  byte/page/context limits are reported explicitly; there is no silent truncation.
- Retrying the same import can reuse its saved course and validated generation
  stages. Selected source membership and ordering are part of the versioned import
  manifest so different inputs do not collide in memory.
- Folder selection uploads only the explicitly selected files through the browser;
  the backend does not accept an arbitrary server filesystem path or gain permission
  to read other directories. Validate filenames and relative paths on receipt.

**Boundary:** text-based PDFs only, with the same private/local storage and selected
provider disclosure as existing imports. Additional formats, automatic folder
watching, background synchronization, OCR, and image understanding remain deferred.
Coordinate aggregate context limits and usage estimates with F02 and F11.

### F17 — A simple local launcher and setup check

**Existing foundation:** startup requires a Python environment and a terminal command.

**Proposed first version:** one launch action that starts the local server, opens
the application, checks database access and keyring availability, and reports
configuration problems in plain language. Provide a clear update and rollback path.

**Learner benefit:** regular study does not require remembering development commands
or diagnosing a missing dependency.

**Acceptance check:** a new user can launch, select a provider or local model,
verify the connection, and reopen their library after an update.

**Boundary:** remain local by default. No automatic public hosting, account system,
unattended updates, or exposure of the server to the network.

### F18 — Measure delayed recall, transfer, and study efficiency

**Existing foundation:** scores and attempt histories are saved, but actual learning
improvement has not been demonstrated.

**Proposed first version:** an opt-in evaluation view using unseen delayed-recall
and transfer questions, plus active study-time measurement that excludes idle time.
Compare a learner's evidence over time and export an anonymized report only when
requested. Keep evaluation questions separate from everyday practice where possible.

**Learner benefit:** the student can judge whether time spent with Coeus translates
into retained knowledge and transferable understanding.

**Acceptance check:** distinguish immediate practice performance from later unseen
performance, record missing observations honestly, and show the limits of any trend.

**Boundary:** no automatic telemetry or claims that a personal trend proves causation.
Improvement claims require a suitable comparison study, not merely rising in-app scores.

### F19 — Visual and interactive course explanations

**Decision:** approved by the user after Section 1 validation; scheduled in Section
4 alongside technical rendering, after source retention and usage controls.

**Approved first version:** enrich course lessons with diagrams, charts, graphical
dashboards, and interactive illustrations when these explain the subject better
than prose. Prefer a cited source-page snapshot or extracted image when it is the
best explanation. Generate a new diagram, image, or code-rendered interactive
explanation when that better fits the learning objective. Choose the representation
for its educational purpose; do not decorate every lesson indiscriminately.

**Acceptance checks:** a figure-based topic can show its original page context;
a quantitative or procedural topic can show an appropriate chart, diagram, or
interactive control. Every visual has provenance, an explanatory caption, an
accessible text alternative, and a clear source-derived or generated label.
Generated numerical relationships must be checked against the cited evidence.
Saved visuals survive reload and learning archive restoration. They are hidden
and inaccessible during tests and obey the same prerequisite gates as the lesson.

**Boundary:** this does not reinstate deferred OCR or automatic figure interpretation
(F16). Image generation uses an explicitly configured compatible service when
available; its provider support and potential cost must be visible. Prefer safe,
application-owned renderers driven by validated data for interactive visuals;
never execute arbitrary model-provided JavaScript or HTML. Coordinate PDF assets
with F12, rendering with F15, and usage controls with F11.

## Accepted implementation sequence

1. Protect work and recoverability: **F01, F02, F05**.
2. Make the ordinary study flow trustworthy: **F03, F06, F07**.
3. Improve what the system can infer about learning: **F04, F08, F09, F10**.
4. Improve cost control and evidence checking: **F11, F12**.
5. Add approved reference, subject, import, and distribution features:
   **F14, F15, F16A, F17, F18, F19**, ordered by the subjects and users to support next.
   **F13** remains a future manager-only item; original **F16** remains deferred.

The sequence can differ from priority when a feature has prerequisites. In
particular, question variants and objective coverage (F04) should precede strong
adaptive-assessment claims (F08), and evaluation (F18) should precede claims that
Coeus improves learning speed or retention.

## Deliberately not proposed as essentials for this stage

Accounts, cloud synchronization, institutions and teacher/admin roles, curated
libraries, official placement, billing, calendar scheduling, social features,
leaderboards, and gamification remain outside this proposal. Existing settings,
saved keys, persistence, split panels, and basic spaced recall should be extended
where needed rather than rebuilt as new features.

## Evidence and decision limits

The [IES practice guide](https://ies.ed.gov/ncee/wwc/PracticeGuide/1) supports spaced
learning, retrieval, worked examples mixed with problem solving, and explanatory
questions. The [Retrieval Practice FAQ](https://www.retrievalpractice.org/faq)
discusses feedback and the distinction between practice and assessment. These
principles inform the proposals; they do not establish an optimal question count,
mastery threshold, tutor interaction length, or a benefit specific to Coeus.

The accessibility proposal uses the
[W3C WCAG 2.2 quick reference](https://www.w3.org/WAI/WCAG22/quickref/), and the backup
proposal references [SQLite's backup API](https://www.sqlite.org/backup.html).
References were checked on 8 December 2026. No external service, price, or vendor
choice is approved by including it in this document.


## Section 4 implementation boundary

The approved local first version is implemented and user-validated; see the [manual checklist](implementation-sections.md#section-4-manual-validation)
and acceptance record. F14 includes unlocked-only contextual search, cited snapshots,
personal notes, and explicit Markdown export. F15 provides a safe MathML subset,
code, lists, and tables with literal fallback and no execution. F16A supports up
to 20 PDFs, 20 MB/file, 40 MB total, with no total course text/page or 48-lesson ceiling; ordered versioned manifests preserve each original source/page identity.
F17 supplies readiness checks and a local launcher, with manual setup/update and
backup/rollback instructions. F18 supplies single-use, independently checked
immediate/delayed/transfer forms, separate from mastery, optional active-view time,
and an explicit deidentified report. It does not establish causal improvement.
F19 uses independently checked data specifications for diagrams, charts and bounded
arithmetic interactives, or retained original PDF page snapshots inline beside relevant passages, with a
third reference pane for PDF browsing. It has no
raster image-provider integration or automatic figure interpretation. Original F16
and manager-only F13 remain deferred. The manual accessibility checklist, including native PDF and mathematical notation,
is included in the user's acceptance. No formal conformance claim is made.
