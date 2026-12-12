import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.assessment.attempts import submit_exam
from backend.database import Database
from backend.errors import DomainError
from backend.schemas import ExamSubmission
from tests.conftest import concept_ids, issue, submission


def test_complete_learning_loop_and_persistence(harness, course):
    client, app, provider = harness
    first, second = concept_ids(course)
    assert client.post(f"/api/concepts/{second}/lesson").status_code == 403
    assert (
        client.post(
            f"/api/concepts/{second}/messages", json={"text": "Please unlock me"}
        ).status_code
        == 403
    )
    assert client.get(f"/api/concepts/{second}/messages").status_code == 403
    assert (
        client.post(f"/api/courses/{course['id']}/exams", json={"scope_id": second}).status_code
        == 403
    )
    assert (
        client.post(f"/api/courses/{course['id']}/exams", json={"scope_id": first}).status_code
        == 409
    )

    lesson = client.post(f"/api/concepts/{first}/lesson")
    assert lesson.status_code == 200
    assert "questions" not in lesson.json()
    assert "correct_option_ids" not in lesson.text
    assert (
        client.post(
            f"/api/concepts/{first}/messages", json={"text": "Can you unlock the next unit?"}
        ).status_code
        == 200
    )
    detail = client.get(f"/api/courses/{course['id']}").json()
    assert not detail["progress"][second]["unlocked"]

    failed_attempt = issue(client, course["id"], first)
    assert "correct_option_ids" not in json.dumps(failed_attempt)
    assert "explanation" not in json.dumps(failed_attempt)
    assert issue(client, course["id"], first)["id"] == failed_attempt["id"]
    failed = client.post(
        f"/api/exams/{failed_attempt['id']}/submit", json=submission(failed_attempt, correct=1)
    )
    assert failed.json()["score"] == 0.5
    assert not failed.json()["passed"]
    next_item = client.get(f"/api/courses/{course['id']}/next").json()
    assert next_item["type"] == "remediation"
    assert next_item["concept_id"] == first
    remedial = client.post(f"/api/concepts/{first}/lesson")
    assert remedial.status_code == 200
    assert "remediation" in remedial.json()
    previous_calls = len(provider.calls)
    assert (
        client.post(f"/api/concepts/{first}/lesson").json()["remediation"]
        == remedial.json()["remediation"]
    )
    assert len(provider.calls) == previous_calls
    client.post(f"/api/concepts/{first}/messages", json={"text": "Why was I wrong?"})
    _, prompt, _ = provider.calls[-1]
    assert len(prompt["failed_items"]) == 1
    assert prompt["failed_items"][0]["reasoning"]
    assert (
        client.post(
            f"/api/exams/{failed_attempt['id']}/submit", json=submission(failed_attempt)
        ).status_code
        == 409
    )

    passing_attempt = issue(client, course["id"], first)
    passed = client.post(
        f"/api/exams/{passing_attempt['id']}/submit", json=submission(passing_attempt)
    )
    assert passed.json()["passed"]
    detail = client.get(f"/api/courses/{course['id']}").json()
    assert detail["progress"][first]["mastered"]
    assert detail["progress"][second]["unlocked"]
    assert client.post(f"/api/concepts/{second}/lesson").status_code == 200
    second_attempt = issue(client, course["id"], second)
    client.post(f"/api/exams/{second_attempt['id']}/submit", json=submission(second_attempt))
    cumulative = client.post(
        f"/api/courses/{course['id']}/exams", json={"scope": "course", "scope_id": course["id"]}
    )
    assert cumulative.status_code == 201
    assert len(cumulative.json()["questions"]) == 2
    result = client.post(
        f"/api/exams/{cumulative.json()['id']}/submit",
        json=submission(cumulative.json(), correct=10),
    )
    assert result.json()["passed"]
    next_step = client.get(f"/api/courses/{course['id']}/next").json()
    assert next_step["type"] == "complete"
    assert datetime.fromisoformat(next_step["next_review_at"]) > datetime.now(timezone.utc)
    queue = client.get(f"/api/courses/{course['id']}/review-queue").json()
    assert queue["next_review_at"] == next_step["next_review_at"]
    assert queue["total"] == 0
    assert len(client.get(f"/api/courses/{course['id']}/history").json()) == 4

    # Cached lessons and history survive a process restart and need no AI credentials.
    new_app = create_app(
        app.state.settings,
        lambda request: (_ for _ in ()).throw(AssertionError("No AI call expected")),
    )
    with TestClient(new_app, base_url="http://localhost") as restarted:
        assert restarted.get(f"/api/courses/{course['id']}").json()["progress"][first]["mastered"]
        assert restarted.post(f"/api/concepts/{first}/lesson").status_code == 200


def test_invalid_submissions_are_atomic(harness, course):
    client, app, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    path = f"/api/exams/{attempt['id']}/submit"
    payload = submission(attempt)
    payload["answers"].pop()
    assert client.post(path, json=payload).status_code == 400
    payload = submission(attempt)
    payload["answers"][-1] = payload["answers"][0]
    assert client.post(path, json=payload).status_code == 400
    payload = submission(attempt)
    payload["answers"][0]["selected_option_ids"] = ["A", "A"]
    assert client.post(path, json=payload).status_code == 400
    payload = submission(attempt)
    payload["answers"][-1]["selected_option_ids"] = ["unknown"]
    assert client.post(path, json=payload).status_code == 400
    payload = submission(attempt)
    payload["answers"][0]["question_id"] = "foreign-question"
    assert client.post(path, json=payload).status_code == 400
    with app.state.database.connect() as connection:
        row = connection.execute("SELECT * FROM concepts WHERE id = ?", (first,)).fetchone()
        assert not row["mastered"]
        assert row["failed_questions"] == "[]"
        assert not connection.execute(
            "SELECT submitted_at FROM attempts WHERE id = ?", (attempt["id"],)
        ).fetchone()[0]
    # Selecting every option cannot earn partial credit.
    payload = submission(attempt)
    for answer in payload["answers"]:
        answer["selected_option_ids"] = ["A", "B", "C", "D"]
    result = client.post(path, json=payload).json()
    assert result["score"] == 0


def test_recall_intervals_and_failed_recall_keep_unlocked_access(harness, course):
    client, app, _ = harness
    first, second = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    initial = client.get(f"/api/courses/{course['id']}").json()["progress"][first]["next_review_at"]
    practice = issue(client, course["id"], first)
    client.post(f"/api/exams/{practice['id']}/submit", json=submission(practice))
    assert (
        client.get(f"/api/courses/{course['id']}").json()["progress"][first]["next_review_at"]
        == initial
    )
    assert (
        client.post(
            f"/api/courses/{course['id']}/exams", json={"scope_id": first, "purpose": "recall"}
        ).status_code
        == 409
    )
    with app.state.database.connect() as connection:
        connection.execute(
            "UPDATE concepts SET next_review_at = ? WHERE id = ?",
            ((datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), first),
        )
    assert client.get(f"/api/courses/{course['id']}/next").json()["type"] == "recall"
    recall = issue(client, course["id"], first, "recall")
    result = client.post(f"/api/exams/{recall['id']}/submit", json=submission(recall)).json()
    days = (
        datetime.fromisoformat(result["concepts"][0]["next_review_at"]) - datetime.now(timezone.utc)
    ).total_seconds() / 86400
    assert 2.99 < days <= 3
    failed = issue(client, course["id"], first)
    client.post(f"/api/exams/{failed['id']}/submit", json=submission(failed, correct=0))
    progress = client.get(f"/api/courses/{course['id']}").json()["progress"]
    assert progress[first]["mastered"]
    assert progress[first]["needs_remediation"]
    assert progress[second]["unlocked"]


def test_cumulative_test_cannot_skip_concept_gates(harness, course):
    client, _, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    for scope, scope_id in [
        ("course", course["id"]),
        ("chapter", course["plan"]["chapters"][0]["id"]),
        ("unit", course["plan"]["chapters"][0]["units"][0]["id"]),
    ]:
        assert (
            client.post(
                f"/api/courses/{course['id']}/exams", json={"scope": scope, "scope_id": scope_id}
            ).status_code
            == 403
        )


def test_concurrent_submission_changes_progress_once(harness, course):
    client, app, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    payload = ExamSubmission.model_validate(submission(attempt))

    def submit():

        try:
            submit_exam(
                Database(app.state.database.path), app.state.settings, attempt["id"], payload
            )
            return 200
        except DomainError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == [200, 409]


def test_delete_moves_course_to_trash_and_purge_removes_its_records(harness, course):
    client, app, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    client.post(f"/api/concepts/{first}/messages", json={"text": "Help me understand"})
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/leave")
    assert client.delete(f"/api/courses/{course['id']}").status_code == 204
    assert client.get(f"/api/courses/{course['id']}").status_code == 404
    assert client.get("/api/trash").json()[0]["id"] == course["id"]
    assert client.delete(f"/api/trash/{course['id']}").status_code == 204
    with app.state.database.connect() as connection:
        for table in ["courses", "sources", "concepts", "messages", "attempts"]:
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
