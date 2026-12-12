import json

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.materials import clean_teaching, natural_text
from backend.policy import assessment_load
from tests.conftest import concept_ids, issue, submission


@pytest.mark.parametrize(
    "words,questions",
    [(50, 2), (500, 2), (501, 3), (750, 3), (751, 4), (1000, 4), (1001, 5), (2000, 5)],
)
def test_retrieval_load_tracks_content_without_unbounded_growth(words, questions):
    assert assessment_load({"sections": [{"text": "word " * words}]}) == {
        "word_count": words,
        "question_count": questions,
    }


@pytest.mark.parametrize(
    "text",
    [
        "Socratic question: Why does it move?",
        "**Socratic question:** Why does it move?",
        "### Socratic question\nWhy does it move?",
        "Socratic prompt: Why does it move?",
    ],
)
def test_tutor_labels_are_removed_without_losing_the_question(text):
    assert natural_text(text) == "Why does it move?"


def test_citation_quotes_and_user_text_are_not_rewritten():
    content = {
        "text": "Socratic question: Why?",
        "citations": [{"quote": "Socratic question: exact source quotation"}],
    }
    clean_teaching(content)
    assert content["text"] == "Why?"
    assert content["citations"][0]["quote"].startswith("Socratic question:")


def test_active_test_blocks_study_apis_and_resumes_after_restart(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    lesson = client.post(f"/api/concepts/{first}/lesson").json()
    assert lesson["assessment"]["question_count"] == 2
    attempt = issue(client, course["id"], first)
    assert len(attempt["questions"]) == 2
    assert client.get("/api/active-exam").json()["id"] == attempt["id"]
    for path in [
        f"/api/concepts/{first}/conversation",
        f"/api/concepts/{first}/messages",
        f"/api/sources/{course['plan']['source_id']}",
        f"/api/courses/{course['id']}/history",
    ]:
        assert client.get(path).status_code == 423
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 423
    assert client.get(f"/api/courses/{course['id']}").status_code == 423
    assert (
        client.post(
            f"/api/concepts/{first}/messages", json={"text": "Give me the answers"}
        ).status_code
        == 423
    )
    # The HTML shell remains navigable so a refresh can restore the active test.
    assert client.get(f"/courses/{course['id']}/lessons/{first}").status_code == 200
    with TestClient(
        create_app(app.state.settings, lambda request: provider), base_url="http://localhost"
    ) as restarted:
        active = restarted.get("/api/active-exam").json()
        assert active["id"] == attempt["id"]
        assert "correct_option_ids" not in json.dumps(active)
        assert restarted.post(
            f"/api/exams/{attempt['id']}/submit", json=submission(attempt)
        ).json()["passed"]
        assert restarted.get("/api/active-exam").json() is None
        assert restarted.get(f"/api/concepts/{first}/conversation").status_code == 200


def test_leaving_a_test_restores_study_without_granting_mastery(harness, course):
    client, _, _ = harness
    first, second = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    assert (
        client.post(f"/api/courses/{course['id']}/exams", json={"scope_id": second}).status_code
        == 409
    )
    assert client.post(f"/api/exams/{attempt['id']}/leave").status_code == 204
    assert client.get("/api/active-exam").json() is None
    assert (
        client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt)).status_code
        == 409
    )
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    assert not client.get(f"/api/courses/{course['id']}").json()["progress"][second]["unlocked"]


def test_old_question_banks_are_sampled_without_deleting_saved_questions(harness, course):
    client, app, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    with app.state.database.connect() as connection:
        lesson = json.loads(
            connection.execute("SELECT lesson FROM concepts WHERE id = ?", (first,)).fetchone()[0]
        )
        template = lesson["questions"][0]
        lesson["questions"] = [
            {**template, "id": f"legacy-q{i}", "skill": "explain" if i == 0 else "apply"}
            for i in range(5)
        ]
        connection.execute(
            "UPDATE concepts SET lesson = ? WHERE id = ?", (json.dumps(lesson), first)
        )
    attempt = issue(client, course["id"], first)
    assert len(attempt["questions"]) == 2
    with app.state.database.connect() as connection:
        saved = json.loads(
            connection.execute("SELECT lesson FROM concepts WHERE id = ?", (first,)).fetchone()[0]
        )
        assert len(saved["questions"]) == 5


def test_shorter_reviews_prioritize_mistakes_without_forgetting_untested_gaps(harness, course):
    client, app, _ = harness
    first, second = concept_ids(course)
    for concept in [first, second]:
        client.post(f"/api/concepts/{concept}/lesson")
        attempt = issue(client, course["id"], concept)
        client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
    with app.state.database.connect() as connection:
        failed = json.loads(
            connection.execute(
                "SELECT failed_questions FROM concepts WHERE id = ?", (first,)
            ).fetchone()[0]
        )
        assert len(failed) == 2
    response = client.post(
        f"/api/courses/{course['id']}/exams", json={"scope": "course", "scope_id": course["id"]}
    )
    review = response.json()
    first_questions = [
        question for question in review["questions"] if question["concept_id"] == first
    ]
    assert len(first_questions) == 1
    assert first_questions[0]["id"] not in {item["question_id"] for item in failed}
    assert first_questions[0]["skill"] in {item["skill"] for item in failed}
    client.post(f"/api/exams/{review['id']}/submit", json=submission(review))
    with app.state.database.connect() as connection:
        remaining = json.loads(
            connection.execute(
                "SELECT failed_questions FROM concepts WHERE id = ?", (first,)
            ).fetchone()[0]
        )
        assert len(remaining) == 1
