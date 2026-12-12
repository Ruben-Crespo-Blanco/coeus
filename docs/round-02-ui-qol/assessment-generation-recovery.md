# Unpublished assessment disagreement recovery

Completion: **done and user-accepted on 12 December 2026**. See the
[acceptance record](../acceptance-2026-12-12.md) for scope and the distinction
between user sign-off and agent verification.

Implemented: 10 December 2026. **Status: automated checks pass; done and user-accepted on 12 December 2026.** This is a generation-recovery fix, not a change
to progression, grading or the remaining UI implementation groups.

## Diagnosed failure

Generation `1838b5597d714902a0ca2b6df33ff528` failed at **AssessmentAudit**.
All three recorded attempts reported `bank_disagreement` for `q3`: the independent
solver found ambiguity or a conflicting answer key. This was an assessment quality
failure, not a PDF parsing, credential or course-organization error.

Read-only inspection confirmed that the unpublished bank is recoverable: the
disputed slot can be replaced while retaining the other two questions. No learner
answers, correct choices, source quotations or assessment keys are disclosed here.
No live provider call, retry or modification of the user's records was performed.

## Corrected workflow

1. Reuse valid teaching and a compatible private provisional question bank.
2. Treat a well-formed independent disagreement as a rejection, rather than asking
   the judge repeatedly to converge on the author's answer.
3. Generate replacements only for the disputed unpublished IDs. Keep all other
   questions unchanged, preserve the question count, skill/difficulty targets and
   whether the slot requires multiple correct choices. Reject near-duplicate
   scenarios or a replacement that reduces required coverage.
4. Independently solve the full merged bank again, without disclosing author keys
   or explanations to the judge. Require unambiguous agreement and checked citations.
5. Publish only after the bank passes. One replacement round is allowed per
   generation/resume invocation. If disagreement persists, generation stops safely;
   an explicit resume can attempt another targeted replacement.

Formatting, missing-field and citation errors still receive bounded repairs.
Transport failures are not automatically retried. All model requests, including
replacement/repair calls, remain subject to ordinary usage/spending limits.

Private provisional state is stored in existing `app_state` records and matched
to the current evidence, teaching, provider/model, endpoint and assessment schema.
Compatible pre-fix rejected banks can also be recovered for unpublished concepts.
Successful publication clears this state. Trash/restore preserves it; permanent
course deletion removes it. It is included in private learning archives and is
not exposed through student-facing lesson or diagnostic responses. No schema or
archive-format migration is needed.

Issued tests, published lesson banks, old scores, mastery and prerequisites are
unchanged. This is a quality screen; difficulty labels are targets rather than
empirically calibrated equivalence or a guarantee of correctness.

## Use and validation

Restart the backend so the new recovery code loads. In **Generation tasks**, open
the failed lesson job and choose **Resume unfinished stage**. Alternatively reopen
the pending lesson to enqueue generation. The original source documents do not
need to be uploaded again. Normal provider usage may be billed on resume.

- [x] Resume the reported lesson failure. Verify teaching is reused when its
  cached context is compatible and only the disputed assessment slots are rewritten.
- [x] Check that an unresolved disagreement still prevents lesson publication;
  it must not change mastery, unlock another topic or reduce the question count.
- [x] Confirm no answer key is exposed in lesson pages or generation diagnostics.
- [x] Interrupt/retry generation and confirm private provisional state resumes
  without unnecessarily recreating the valid teaching or unaffected questions.
- [x] Verify ordinary study, objective tests and prerequisite gates afterward.

Verification: the full backend suite passed 140 tests; the additional private-state
cleanup check and the recovery/backup/deletion checks passed afterward (141 backend
tests covered in total). Tests cover targeted replacement, unaffected-question
identity, fixed targets/counts, blind inputs, bounded failure, saved-stage recovery,
and fail-fast independent disagreement. Lint/format checks pass. No paid calls were
made; live model output remains a manual check.
