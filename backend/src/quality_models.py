"""Bounded review contracts; learner report text is never a verifier instruction."""

from typing import Literal

from pydantic import Field

from backend.src.models import AuditedAnswer, CitedText, StrictModel


class IssueReport(StrictModel):
    target_kind: Literal["lesson", "message", "question"]
    target_id: str = Field(min_length=1, max_length=200)
    attempt_id: str | None = Field(default=None, max_length=100)
    category: Literal["inaccurate", "ambiguous", "unsupported", "too_advanced"]
    description: str = Field(min_length=1, max_length=2000)


class ItemCheck(StrictModel):
    answer: AuditedAnswer


class CheckedVariant(AuditedAnswer):
    objective_matches: bool
    skill_matches: bool
    difficulty_matches: bool


class VariantAudit(StrictModel):
    answers: list[CheckedVariant] = Field(min_length=2, max_length=5)


class ContentCheck(StrictModel):
    verdict: Literal["supported", "defective", "inconclusive"]
    rationale: CitedText
    replacement: CitedText | None = None
