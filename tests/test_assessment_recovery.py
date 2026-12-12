import json

import httpx
import pytest

from backend.errors import ContentValidationError, DomainError
from backend.generation.providers import HTTPProvider, ProviderConfig
from backend.schemas import AssessmentAudit, QuestionBank, Teaching
from tests.conftest import TEXT, concept_ids


def test_only_disputed_question_is_replaced_and_rechecked_blindly(harness, course, monkeypatch):
    client, app, provider = harness
    original = provider._generate
    audits = 0

    async def generate(system, prompt, output):
        nonlocal audits
        result = await original(system, prompt, output)
        if output is AssessmentAudit:
            data = json.loads(prompt)
            assert all(set(q) == {"id", "prompt", "options"} for q in data["questions"])
            audits += 1
            if audits == 1:
                result.answers[0].ambiguous = True
        return result

    monkeypatch.setattr(provider, "_generate", generate)
    first, locked = concept_ids(course)
    response = client.post(f"/api/concepts/{first}/lesson")
    assert response.status_code == 200, response.text
    with app.state.database.connect() as c:
        initial = json.loads(
            c.execute(
                "SELECT output FROM generations WHERE owner_id=? AND stage='QuestionBank'", (first,)
            ).fetchone()[0]
        )["questions"]
        saved = json.loads(
            c.execute("SELECT lesson FROM concepts WHERE id=?", (first,)).fetchone()[0]
        )["questions"]
        assert (
            c.execute("SELECT 1 FROM app_state WHERE key=?", (f"lesson-bank:{first}",)).fetchone()
            is None
        )
    assert len(saved) == len(initial)
    assert saved[1:] == initial[1:]
    assert saved[0]["prompt"] != initial[0]["prompt"]
    for field in ("id", "skill", "difficulty"):
        assert saved[0][field] == initial[0][field]
    assert (len(saved[0]["correct_option_ids"]) > 1) == (len(initial[0]["correct_option_ids"]) > 1)
    assert audits == 2
    assert sum(call[2] is Teaching for call in provider.calls) == 1
    assert sum(call[2] is QuestionBank for call in provider.calls) == 1
    assert client.get(f"/api/concepts/{locked}/lesson").status_code == 403
    assert "questions" not in response.json()


def test_persistent_disagreement_stops_and_resume_keeps_teaching_and_other_stages(harness, course):
    client, app, provider = harness
    first = concept_ids(course)[0]
    provider.bad_audit = True
    failed = client.post(f"/api/concepts/{first}/lesson")
    assert failed.status_code == 502
    assert sum(call[2] is AssessmentAudit for call in provider.calls) == 2
    with app.state.database.connect() as c:
        row = c.execute("SELECT lesson,mastered FROM concepts WHERE id=?", (first,)).fetchone()
        assert tuple(row) == (None, 0)
        pending = json.loads(
            c.execute(
                "SELECT data FROM app_state WHERE key=?", (f"lesson-bank:{first}",)
            ).fetchone()[0]
        )
        assert pending["disputed"]
    provider.bad_audit = False
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    assert sum(call[2] is Teaching for call in provider.calls) == 1
    assert sum(call[2] is QuestionBank for call in provider.calls) == 1


def test_valid_blind_disagreement_does_not_prompt_the_judge_to_agree():
    import asyncio

    calls = []
    answer = {
        "question_id": "q1",
        "correct_option_ids": ["A"],
        "ambiguous": True,
        "rationale": {
            "text": "The question is ambiguous.",
            "citations": [{"source_id": "s", "page": 1, "quote": TEXT}],
        },
    }

    def respond(request):
        calls.append(request)
        value = {"answers": [answer, {**answer, "question_id": "q2"}]}
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(value)}}]
            },
        )

    def disagree(value):
        raise ContentValidationError(
            [
                {
                    "path": ["answers", "q1"],
                    "type": "bank_disagreement",
                    "message": "Ambiguous question",
                }
            ]
        )

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", "test-key"), httpx.MockTransport(respond)
    )
    with pytest.raises(DomainError, match="replacement"):
        asyncio.run(
            provider.generate(
                "Check independently", "Blind question input", AssessmentAudit, validator=disagree
            )
        )
    assert len(calls) == 1


def test_provisional_bank_survives_trash_restore_and_is_removed_on_permanent_deletion(
    harness, course
):
    client, app, provider = harness
    first = concept_ids(course)[0]
    provider.bad_audit = True
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 502
    key = f"lesson-bank:{first}"
    client.delete(f"/api/courses/{course['id']}")
    client.post(f"/api/trash/{course['id']}/restore")
    with app.state.database.connect() as c:
        assert c.execute("SELECT 1 FROM app_state WHERE key=?", (key,)).fetchone()
    client.delete(f"/api/courses/{course['id']}")
    client.delete(f"/api/trash/{course['id']}")
    with app.state.database.connect() as c:
        assert c.execute("SELECT 1 FROM app_state WHERE key=?", (key,)).fetchone() is None
