"""Validated API/content contracts; class names also identify persisted generation stages."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Citation(StrictModel):
    source_id: str = ""
    source_title: str = Field(default="", max_length=500)
    source_kind: Literal["pdf", "external"] | None = None
    page: int = Field(default=1, ge=1)
    quote: str = Field(default="", max_length=500)
    excerpt_id: str | None = None

    @model_validator(mode="after")
    def evidence_reference(self):
        if not self.excerpt_id and (not self.source_id or len(self.quote) < 8):
            raise ValueError(
                "Citations need a supplied excerpt_id, or source_id, page and an exact quote of at least 8 characters."
            )
        return self


class ConceptPlan(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=1000)
    source_pages: list[int] = Field(min_length=1, max_length=20)


class UnitPlan(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    concepts: list[ConceptPlan] = Field(min_length=1, max_length=6)


class ChapterPlan(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    units: list[UnitPlan] = Field(min_length=1, max_length=8)


class CoursePlan(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=3000)
    chapters: list[ChapterPlan] = Field(min_length=1)


class CitedText(StrictModel):
    text: str = Field(min_length=1, max_length=12000)
    citations: list[Citation] = Field(min_length=1, max_length=10)


class LessonSection(CitedText):
    title: str = Field(min_length=1, max_length=200)


class Option(StrictModel):
    id: Literal["A", "B", "C", "D", "E", "F"]
    text: str = Field(min_length=1, max_length=1000)


class Question(StrictModel):
    id: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=3000)
    options: list[Option] = Field(min_length=4, max_length=6)
    correct_option_ids: list[str] = Field(min_length=1, max_length=5)
    explanation: CitedText
    skill: Literal["explain", "apply", "transfer"] = "apply"
    difficulty: Literal["foundation", "standard", "stretch"] = "standard"

    @model_validator(mode="after")
    def valid_choices(self):
        option_ids = [option.id for option in self.options]
        if len(set(option_ids)) != len(option_ids):
            raise ValueError("Option IDs must be unique.")
        correct = set(self.correct_option_ids)
        if len(correct) != len(self.correct_option_ids) or not correct < set(option_ids):
            raise ValueError("Correct choices must be unique, valid, and include a distractor.")
        if len({option.text.strip().casefold() for option in self.options}) != len(option_ids):
            raise ValueError("Option texts must be distinct.")
        return self


class Teaching(StrictModel):
    sections: list[LessonSection] = Field(min_length=1, max_length=5)
    socratic_question: CitedText | None = None
    issues: list[CitedText] = Field(default_factory=list, max_length=5)


class QuestionBank(StrictModel):
    questions: list[Question] = Field(min_length=2, max_length=5)

    @model_validator(mode="after")
    def unique_questions(self):
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Question IDs must be unique.")
        if not any(len(q.correct_option_ids) > 1 for q in self.questions):
            raise ValueError("Include at least one question with multiple correct choices.")
        return self


class Lesson(Teaching, QuestionBank):
    pass


class TutorReply(CitedText):
    issues: list[CitedText] = Field(default_factory=list, max_length=5)


class GapHypothesis(StrictModel):
    label: str = Field(min_length=1, max_length=160)
    explanation: str = Field(min_length=1, max_length=1500)
    related_gap_ids: list[str] = Field(default_factory=list, max_length=8)


class Understanding(StrictModel):
    demonstrated: list[Literal["explain", "apply", "reason"]] = Field(max_length=3)
    remaining_gaps: list[str] = Field(max_length=8)
    summary: str = Field(min_length=1, max_length=2500)
    hypotheses: list[GapHypothesis] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def unique_demonstrations(self):
        if len(set(self.demonstrated)) != len(self.demonstrated):
            raise ValueError("Each demonstrated area must appear only once.")
        return self


class TutorTurn(TutorReply):
    understanding: Understanding


class ProviderPreferences(StrictModel):
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=2000)
    api_key: str | None = Field(default=None, max_length=4000)


class AuditedAnswer(StrictModel):
    question_id: str
    correct_option_ids: list[str] = Field(min_length=1, max_length=5)
    ambiguous: bool
    rationale: CitedText


class AssessmentAudit(StrictModel):
    answers: list[AuditedAnswer] = Field(min_length=2, max_length=5)


class TutorMessage(StrictModel):
    web_search: bool = False
    search_query: str = Field(default="", max_length=250)
    text: str = Field(min_length=1, max_length=6000)
    client_id: str | None = Field(default=None, min_length=1, max_length=100)
    mode: Literal["auto", "brief", "example", "challenge"] = "auto"


class ExamRequest(StrictModel):
    scope: Literal["concept", "unit", "chapter", "course"] = "concept"
    scope_id: str = Field(min_length=1, max_length=100)
    purpose: Literal["practice", "recall", "bank_practice"] = "practice"
    preparation_id: str | None = Field(default=None, min_length=1, max_length=100)


class Answer(StrictModel):
    question_id: str
    selected_option_ids: list[str] = Field(min_length=1, max_length=6)
    reasoning: str = Field(default="", max_length=6000)


class ExamSubmission(StrictModel):
    answers: list[Answer] = Field(min_length=1, max_length=1000)


class IssueReport(StrictModel):
    target_kind: Literal["lesson", "message", "question", "connection"]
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


class FreshVariant(CheckedVariant):
    novel_scenario: bool


class FreshTestAudit(StrictModel):
    answers: list[FreshVariant] = Field(min_length=2, max_length=5)


class ContentCheck(StrictModel):
    verdict: Literal["supported", "defective", "inconclusive"]
    rationale: CitedText
    replacement: CitedText | None = None


class ImportStart(StrictModel):
    goal: str = Field(min_length=1, max_length=2000)
    retain_pdf: bool = False
    source_policy: str = "supplement"


class RestoreRequest(StrictModel):
    preview_id: str
