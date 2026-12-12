"""Synthetic model replies keep integration tests deterministic and free of API charges."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.app import create_app
from backend.config import Settings
from backend.errors import DomainError
from backend.schemas import (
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
        if output.__name__ == "QuestionReplacements":
            scenarios = [
                [
                    "A suspended sign rests between two differently angled support cables. Select the justified force-balance conclusions.",
                    "A hydraulic lift raises a heavy platform slowly. Identify the supported pressure and force relationships.",
                ],
                [
                    "An elevator begins descending while carrying cargo. Determine the valid interpretations of the scale reading.",
                    "A parachute opens during a fall. Choose the supported explanations of the changing acceleration.",
                ],
                [
                    "A compressed spring pushes two carts apart. Evaluate the supported interaction and motion statements.",
                    "A magnet pulls a steel sphere sideways on a smooth table. Identify the resulting changes in its velocity.",
                ],
            ]
            requirements = data.get("additional_requirements", {})
            avoid = set(
                requirements.get("avoid_prompts", [])
                + requirements.get("previous_questions", [])
                + [slot["previous_prompt"] for slot in data["slots"]]
            )
            pool = [prompt for pair in scenarios for prompt in pair] + [
                "A rollercoaster crosses a loop near its highest point. Evaluate competing physical interpretations of the observations.",
                "An elastic cord arrests a falling climber. Select the measurements that distinguish force from momentum changes.",
                "A revolving door slows after a pedestrian releases it. Diagnose the causal explanations offered by the observers.",
                "A football goalkeeper catches a fast ball with yielding arms. Assess the supported predictions for the interaction.",
                "A cart rolls across a boundary between rough and smooth surfaces. Interpret the change in its recorded trajectory.",
                "A dropped package lands on a moving conveyor belt. Relate the successive motion phases to the contact conditions.",
                "A centrifuge separates particles of different sizes. Identify the defensible causal assumptions in the proposed model.",
                "A hovercraft crosses a patch of still water. Compare the explanatory hypotheses for the observed path.",
                "A fishing line bends while lifting a submerged weight. Determine the observations that can test the claimed relationships.",
                "A child jumps from a small boat towards a floating pier. Analyze the predictions made by competing explanations.",
            ]
            available = [prompt for prompt in pool if prompt not in avoid]
            questions = []
            for i, slot in enumerate(data["slots"]):
                questions.append(
                    {
                        "id": slot["id"],
                        "prompt": available[i],
                        "skill": slot["skill"],
                        "difficulty": slot["difficulty"],
                        "options": [
                            {"id": "A", "text": "Net force changes velocity."},
                            {"id": "B", "text": "Acceleration depends on mass and net force."},
                            {"id": "C", "text": "Net force never changes motion."},
                            {"id": "D", "text": "Mass has no role in acceleration."},
                        ],
                        "correct_option_ids": ["A", "B"] if slot["multiple_correct"] else ["A"],
                        "explanation": cited,
                    }
                )
            return output.model_validate({"questions": questions})
        if output.__name__ in {"VariantAudit", "FreshTestAudit"}:
            return output.model_validate(
                {
                    "answers": [
                        {
                            "question_id": q["id"],
                            "correct_option_ids": ["A"] if self.bad_audit else ["A", "B"],
                            "ambiguous": False,
                            "rationale": cited,
                            **(
                                {"novel_scenario": True}
                                if output.__name__ == "FreshTestAudit"
                                else {}
                            ),
                            "objective_matches": True,
                            "skill_matches": True,
                            "difficulty_matches": True,
                        }
                        for q in data["questions"]
                    ]
                }
            )
        if output is QuestionBank and data.get("test_preparation"):
            scenarios = [
                "A bicycle brakes on wet pavement. Identify the supported conclusions about its changing velocity.",
                "Compare rival experiments using balloons to move small vehicles. Which controls establish a causal link?",
                "A crane lowers construction supplies at constant speed. Explain the required interaction between the loads and cables.",
                "An astronaut tosses equipment outside a space station. Evaluate predictions about the subsequent motion.",
                "Wind drives a sailing boat across a lake. Select the measurements needed to distinguish competing models.",
                "A rock slides down a slope with friction. Assess which proposed explanations agree with the observations.",
                "Two skaters push apart on an ice rink. Determine what their unequal masses imply for the resulting motion.",
                "An instrument records a bouncing ball during impact. Choose scientifically justified interpretations of the trace.",
                "Cargo shifts when a train changes direction. Infer the constraints on the interactions that caused the change.",
                "A satellite follows a curved orbit. Judge whether each proposed inference about its trajectory is defensible.",
                "Students measure a spring stretched by several weights. Identify which claims the results actually support.",
                "A swimmer accelerates from a pool wall. Relate the observed change to the forces exerted during contact.",
                "Dust settles inside a slowly turning laboratory chamber. Distinguish the reasoning behind alternative hypotheses.",
                "A truck tows a trailer up a steep road. Evaluate the consistency of the stated physical predictions.",
                "A pendulum reaches the lowest point of its swing. Select the appropriate evidence for the proposed explanation.",
                "An air hockey puck collides with a barrier. Identify which consequences follow from a change of direction.",
                "Water propels a garden sprinkler in circles. Diagnose the mistakes in several student arguments.",
                "A passenger steps onto an escalator. Compare the explanatory power of different descriptions of the event.",
                "A rubber band launches a paper glider. Decide which additional observations would resolve the disagreement.",
                "A rowing crew changes its stroke rate. Analyze the relationship between the intervention and its measured outcome.",
            ]
            used = set(data["previous_questions"])
            available = [p for p in scenarios if p not in used]
            return output.model_validate(
                {
                    "questions": [
                        {
                            "id": slot["id"],
                            "prompt": available[i],
                            "skill": slot["skill"],
                            "difficulty": slot["difficulty"],
                            "options": [
                                {"id": "A", "text": "The motion depends on net force."},
                                {"id": "B", "text": "Mass affects acceleration."},
                                {"id": "C", "text": "Net force has no effect."},
                                {"id": "D", "text": "Mass never matters."},
                            ],
                            "correct_option_ids": ["A", "B"],
                            "explanation": cited,
                        }
                        for i, slot in enumerate(data["slots"])
                    ]
                }
            )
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
    # Existing failure-contract tests inspect a single run. Recovery has its own enabled tests.
    settings = Settings(
        data_dir=tmp_path, external_research=False, automatic_generation_recovery=False
    )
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
