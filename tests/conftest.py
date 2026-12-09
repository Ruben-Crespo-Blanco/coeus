"""Synthetic model replies keep integration tests deterministic and free of API charges."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.app import create_app
from backend.config import Settings
from backend.src.errors import DomainError
from backend.src.models import (
    AssessmentAudit,
    CoursePlan,
    Lesson,
    QuestionBank,
    Teaching,
    TutorReply,
    TutorTurn,
)

TEXT = "Forces change the motion of objects. Acceleration is proportional to the net force."


def make_pdf(text=TEXT, encrypted=False, blank=False):
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if not blank:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("password")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.bad_citation = False
        self.bad_audit = False
        self.citation_source_index = 0
        self.fail = False
        self.demonstrated = []
        self.remaining_gaps = ["Explain the concept and apply it to a new example."]

    async def generate(self, system, prompt, output, *, validator=None, on_attempt=None):
        result = await self._generate(system, prompt, output)
        data = result.model_dump()
        try:
            if validator:
                validator(data)
        except DomainError as error:
            if on_attempt:
                on_attempt(1, "invalid", json.dumps(data), getattr(error, "issues", []))
            raise
        result = output.model_validate(data)
        if on_attempt:
            on_attempt(1, "validated", result.model_dump_json(), [])
        return result

    async def _generate(self, system, prompt, output):
        data = json.loads(prompt)
        self.calls.append((system, data, output))
        if self.fail:
            raise DomainError("Simulated provider failure", 502)
        if output is CoursePlan:
            return CoursePlan.model_validate(
                {
                    "title": "Mechanics",
                    "summary": "Learn force and motion.",
                    "chapters": [
                        {
                            "title": "Foundations",
                            "units": [
                                {
                                    "title": "Motion",
                                    "concepts": [
                                        {
                                            "title": "Forces",
                                            "objective": "Explain forces",
                                            "source_pages": [1],
                                        },
                                        {
                                            "title": "Acceleration",
                                            "objective": "Apply acceleration",
                                            "source_pages": [1],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            )
        source_id = data["sources"][self.citation_source_index]["source_id"]
        citation = {
            "source_id": source_id,
            "page": 1,
            "quote": "invented quotation"
            if self.bad_citation
            else "Forces change the motion of objects.",
        }
        cited = {
            "text": "A net force changes motion. Why would balanced forces differ?",
            "citations": [citation],
        }
        if output is AssessmentAudit:
            return AssessmentAudit.model_validate(
                {
                    "answers": [
                        {
                            "question_id": question["id"],
                            "correct_option_ids": ["A"] if self.bad_audit else ["A", "B"],
                            "ambiguous": False,
                            "rationale": cited,
                        }
                        for question in data["questions"]
                    ]
                }
            )
        if output in {Lesson, Teaching, QuestionBank}:
            value = {
                "sections": [{"title": "Forces and change", **cited}],
                "socratic_question": cited,
                "questions": [
                    {
                        "id": f"q{index}",
                        "prompt": [
                            "Which statements explain why balanced and unbalanced forces produce different motion?",
                            "A loaded trolley is pushed with a larger net force. Which predictions follow?",
                            "How could you design an experiment to distinguish the effects of mass and force?",
                            "A spacecraft changes direction in empty space. Which physical interpretations are valid?",
                            "Evaluate a claim that constant velocity requires a continual net force.",
                        ][index],
                        "skill": "explain" if index == 0 else "apply" if index == 1 else "transfer",
                        "options": [
                            {"id": "A", "text": "Net force changes motion"},
                            {"id": "B", "text": "More force gives more acceleration"},
                            {"id": "C", "text": "Force always prevents acceleration"},
                            {"id": "D", "text": "Mass has no effect"},
                        ],
                        "correct_option_ids": ["A", "B"],
                        "explanation": cited,
                    }
                    for index in range(data.get("question_count", 5))
                ],
                "issues": [],
            }
            if output is Teaching:
                value.pop("questions")
            elif output is QuestionBank:
                value = {"questions": value["questions"]}
            return output.model_validate(value)
        if output is TutorReply:
            return TutorReply.model_validate({**cited, "issues": []})
        if output is TutorTurn:
            if set(self.demonstrated) == {"explain", "apply", "reason"} and not self.remaining_gaps:
                cited["text"] = (
                    "You have explained, applied, and reasoned about the concept. Take the test."
                )
            return TutorTurn.model_validate(
                {
                    **cited,
                    "issues": [],
                    "understanding": {
                        "demonstrated": self.demonstrated,
                        "remaining_gaps": self.remaining_gaps,
                        "summary": "Learner discussion of forces and motion.",
                    },
                }
            )
        raise AssertionError(output)


class NoResearch:
    async def search(self, query):
        return []


@pytest.fixture
def harness(tmp_path):
    provider = FakeProvider()
    settings = Settings(data_dir=tmp_path, external_research=False)
    app = create_app(settings, lambda request: provider, NoResearch(), exclusive=False)
    with TestClient(app, base_url="http://localhost") as client:
        yield client, app, provider


@pytest.fixture
def course(harness):
    client, _, _ = harness
    response = client.post(
        "/api/courses",
        files={"file": ("mechanics.pdf", make_pdf(), "application/pdf")},
        data={"goal": "Learn mechanics from scratch"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def concept_ids(course):
    return [
        concept["id"]
        for chapter in course["plan"]["chapters"]
        for unit in chapter["units"]
        for concept in unit["concepts"]
    ]


def issue(client, course_id, concept_id, purpose="practice"):
    response = client.post(
        f"/api/courses/{course_id}/exams",
        json={"scope": "concept", "scope_id": concept_id, "purpose": purpose},
    )
    assert response.status_code == 201, response.text
    return response.json()


def submission(attempt, correct=5):
    return {
        "answers": [
            {
                "question_id": question["id"],
                "selected_option_ids": ["A", "B"] if index < correct else ["A"],
                "reasoning": "I think force changes velocity.",
            }
            for index, question in enumerate(attempt["questions"])
        ]
    }
