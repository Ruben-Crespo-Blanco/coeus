import json

from backend.assessment.preparation import read_preparation
from backend.errors import DomainError
from tests.conftest import concept_ids, issue, submission
from tests.test_section_one import wait_job


def open_first(client, course):
    identifier = concept_ids(course)[0]
    assert client.post(f"/api/concepts/{identifier}/lesson").status_code == 200
    return identifier


def prepare(client, course_id, concept_id):
    response = client.post(f"/api/jobs/exams/{course_id}", json={"scope_id": concept_id})
    assert response.status_code == 202, response.text
    job = wait_job(client, response.json()["id"])
    assert job["status"] == "succeeded", job
    return job


def issue_prepared(client, course_id, concept_id, job):
    return client.post(
        f"/api/courses/{course_id}/exams",
        json={"scope_id": concept_id, "preparation_id": job["result"]["preparation_id"]},
    )


def test_every_scored_attempt_is_fresh_but_refresh_recovers_the_same_test(harness, course):
    client, _, provider = harness
    first = open_first(client, course)
    assert client.get(f"/api/courses/{course['id']}/question-bank").json()["count"] == 0
    seen = set()
    for _ in range(3):
        attempt = issue(client, course["id"], first)
        prompts = {q["prompt"] for q in attempt["questions"]}
        assert prompts.isdisjoint(seen)
        seen.update(prompts)
        calls = len(provider.calls)
        assert issue(client, course["id"], first) == attempt
        assert len(provider.calls) == calls
        assert client.get(f"/api/courses/{course['id']}/question-bank").status_code == 423
        client.post(f"/api/exams/{attempt['id']}/leave")
    bank = client.get(f"/api/courses/{course['id']}/question-bank").json()
    assert bank["count"] == len(seen)
    assert bank["concepts"][0]["count"] == len(seen)


def test_practice_reuses_only_seen_questions_and_never_changes_progress(harness, course):
    client, app, provider = harness
    first = open_first(client, course)
    scored = issue(client, course["id"], first)
    client.post(f"/api/exams/{scored['id']}/submit", json=submission(scored, correct=0))
    with app.state.database.connect() as connection:
        before = dict(connection.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone())
        gaps = [tuple(r) for r in connection.execute("SELECT * FROM learning_gaps")]
    provider.fail = True  # No provider is needed for historical practice.
    for correct in (5, 0):
        practice = issue(client, course["id"], first, "bank_practice")
        assert practice["bank_practice"]
        assert {q["id"] for q in practice["questions"]} == {q["id"] for q in scored["questions"]}
        assert "correct_option_ids" not in json.dumps(practice)
        result = client.post(
            f"/api/exams/{practice['id']}/submit", json=submission(practice, correct)
        ).json()
        assert result["bank_practice"] and not result["evaluation"]
    with app.state.database.connect() as connection:
        assert (
            dict(connection.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone())
            == before
        )
        assert [tuple(r) for r in connection.execute("SELECT * FROM learning_gaps")] == gaps
    assert client.get(f"/api/courses/{course['id']}/question-bank").json()["count"] == len(
        scored["questions"]
    )
    assert client.post(f"/api/concepts/{concept_ids(course)[1]}/lesson").status_code == 403


def test_background_preparation_is_private_single_use_and_not_yet_practice(harness, course):
    client, _, provider = harness
    first = open_first(client, course)
    job = prepare(client, course["id"], first)
    assert "questions" not in json.dumps(job) and "correct_option_ids" not in json.dumps(job)
    assert client.get("/api/active-exam").json() is None
    assert client.get(f"/api/courses/{course['id']}/question-bank").json()["count"] == 0
    calls = len(provider.calls)
    wrong = client.post(
        f"/api/courses/{course['id']}/exams",
        json={"scope_id": first, "purpose": "recall", "preparation_id": job["id"]},
    )
    assert wrong.status_code != 201
    response = issue_prepared(client, course["id"], first, job)
    assert response.status_code == 201, response.text
    assert len(provider.calls) == calls
    assert issue_prepared(client, course["id"], first, job).json() == response.json()
    client.post(f"/api/exams/{response.json()['id']}/leave")
    assert issue_prepared(client, course["id"], first, job).status_code == 409
    assert client.get(f"/api/jobs/{job['id']}").json()["result"]["consumed"]
    newer = prepare(client, course["id"], first)
    assert newer["id"] != job["id"]
    assert len(provider.calls) > calls


def test_failed_fresh_generation_never_falls_back_to_old_questions(harness, course):
    client, app, provider = harness
    first = open_first(client, course)
    old = issue(client, course["id"], first)
    client.post(f"/api/exams/{old['id']}/leave")
    with app.state.database.connect() as connection:
        retained = {
            r[0]
            for r in connection.execute(
                "SELECT id FROM generations WHERE stage='QuestionBank' AND status='validated'"
            )
        }
    provider.bad_audit = True
    queued = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    failed = wait_job(client, queued["id"])
    assert failed["status"] == "failed"
    with app.state.database.connect() as connection:
        still_valid = {
            r[0]
            for r in connection.execute(
                "SELECT id FROM generations WHERE stage='QuestionBank' AND status='validated'"
            )
        }
    assert retained <= still_valid
    assert (
        issue_prepared(
            client, course["id"], first, {"result": {"preparation_id": failed["id"]}}
        ).status_code
        == 409
    )
    assert client.get("/api/active-exam").json() is None
    assert (
        sum(c[2].__name__ == "FreshTestAudit" for c in provider.calls) == 3
    )  # First passing test, then two bounded checks.
    client.post(f"/api/jobs/{failed['id']}/resume")
    assert wait_job(client, failed["id"])["status"] == "failed"
    with app.state.database.connect() as connection:
        still_valid = {
            r[0]
            for r in connection.execute(
                "SELECT id FROM generations WHERE stage='QuestionBank' AND status='validated'"
            )
        }
    assert retained <= still_valid
    provider.bad_audit = False
    calls = sum(c[2].__name__ == "QuestionBank" for c in provider.calls)
    client.post(f"/api/jobs/{failed['id']}/resume")
    resumed = wait_job(client, failed["id"])
    assert resumed["status"] == "succeeded", resumed
    assert sum(c[2].__name__ == "QuestionBank" for c in provider.calls) == calls
    fresh = issue_prepared(client, course["id"], first, resumed).json()
    assert {q["prompt"] for q in old["questions"]}.isdisjoint(
        q["prompt"] for q in fresh["questions"]
    )


def test_empty_bank_and_locked_scope_do_not_create_attempts(harness, course):
    client, _, _ = harness
    first = open_first(client, course)
    assert (
        client.post(
            f"/api/courses/{course['id']}/exams",
            json={"scope_id": first, "purpose": "bank_practice"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/jobs/exams/{course['id']}", json={"scope_id": concept_ids(course)[1]}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/jobs/exams/{course['id']}", json={"scope_id": first, "scope": "course"}
        ).status_code
        == 404
    )
    assert client.get("/api/active-exam").json() is None


def test_independent_novelty_rejection_blocks_publication(harness, course, monkeypatch):
    client, _, provider = harness
    first = open_first(client, course)
    original = provider._generate

    async def reused(system, prompt, output):
        value = await original(system, prompt, output)
        if output.__name__ == "FreshTestAudit":
            value.answers[0].novel_scenario = False
        return value

    monkeypatch.setattr(provider, "_generate", reused)
    response = client.post(f"/api/courses/{course['id']}/exams", json={"scope_id": first})
    assert response.status_code == 502
    assert client.get("/api/active-exam").json() is None
    assert client.get(f"/api/courses/{course['id']}/question-bank").json()["count"] == 0


def test_bank_excludes_retired_items_and_held_out_evaluations(harness, course):
    client, app, _ = harness
    first = open_first(client, course)
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/leave")
    with app.state.database.connect() as connection:
        raw = connection.execute(
            "SELECT questions FROM attempts WHERE id=?", (attempt["id"],)
        ).fetchone()[0]
        hidden = json.loads(raw)
        for question in hidden:
            question["id"] = "held-out:" + question["id"]
            question["item_version_id"] = question["id"]
        connection.execute(
            "INSERT INTO attempts (id,course_id,scope,scope_id,purpose,questions,threshold,issued_at,cancelled_at) VALUES ('held-out',?,'concept',?,'evaluation_transfer',?,0.8,'2000','2000')",
            (course["id"], first, json.dumps(hidden)),
        )
        connection.execute(
            "UPDATE assessment_items SET status='retired' WHERE id=?",
            (attempt["questions"][0]["id"],),
        )
    bank = client.get(f"/api/courses/{course['id']}/question-bank").json()
    assert bank["count"] == len(attempt["questions"]) - 1
    practice = issue(client, course["id"], first, "bank_practice")
    assert len(practice["questions"]) == bank["count"]
    assert not any(q["id"].startswith("held-out:") for q in practice["questions"])


def test_cumulative_preparation_resumes_without_regenerating_checked_concepts(
    harness, course, monkeypatch
):

    client, app, provider = harness
    for identifier in concept_ids(course):
        client.post(f"/api/concepts/{identifier}/lesson")
        attempt = issue(client, course["id"], identifier)
        client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    original = provider._generate
    failed = True

    async def interrupted(system, prompt, output):
        data = json.loads(prompt)
        if failed and data.get("test_preparation") and data.get("concept") == "Acceleration":
            raise DomainError("Simulated interruption after the first concept", 502)
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", interrupted)
    queued = client.post(
        f"/api/jobs/exams/{course['id']}", json={"scope": "course", "scope_id": course["id"]}
    ).json()
    assert wait_job(client, queued["id"])["status"] == "failed"
    with app.state.database.connect() as connection:
        saved = read_preparation(connection, queued["id"])
    assert list(saved["items"]) == [concept_ids(course)[0]]
    calls = len(provider.calls)
    failed = False
    client.post(f"/api/jobs/{queued['id']}/resume")
    assert wait_job(client, queued["id"])["status"] == "succeeded"
    assert sum(c[2].__name__ == "QuestionBank" for c in provider.calls[calls:]) == 1
    with app.state.database.connect() as connection:
        resumed = read_preparation(connection, queued["id"])
    assert resumed["items"][concept_ids(course)[0]] == saved["items"][concept_ids(course)[0]]
    response = client.post(
        f"/api/courses/{course['id']}/exams",
        json={"scope": "course", "scope_id": course["id"], "preparation_id": queued["id"]},
    )
    assert response.status_code == 201, response.text
    assert len(response.json()["questions"]) == len(concept_ids(course))


def test_reused_scenario_is_replaced_automatically_without_changing_valid_questions(
    harness, course, monkeypatch
):
    client, app, provider = harness
    first = open_first(client, course)
    original = provider._generate
    audits = []

    async def reject_once(system, prompt, output):
        value = await original(system, prompt, output)
        if output.__name__ == "FreshTestAudit":
            data = json.loads(prompt)
            assert all(set(q) == {"id", "prompt", "options"} for q in data["questions"])
            audits.append(data)
            if len(audits) == 1:
                value.answers[0].novel_scenario = False
        return value

    monkeypatch.setattr(provider, "_generate", reject_once)
    job = prepare(client, course["id"], first)
    assert len(audits) == 2
    assert audits[0]["questions"][1:] == audits[1]["questions"][1:]
    assert audits[0]["questions"][0]["prompt"] != audits[1]["questions"][0]["prompt"]
    replacement = [c[1] for c in provider.calls if c[2].__name__ == "QuestionReplacements"]
    assert len(replacement) == 1 and len(replacement[0]["slots"]) == 1
    assert "correct_option_ids" not in json.dumps(replacement[0])
    assert replacement[0]["additional_requirements"]["fresh_test"] == job["id"]
    with app.state.database.connect() as connection:
        diagnostics = json.loads(
            connection.execute(
                "SELECT diagnostics FROM generations WHERE stage='FreshTestAudit' AND status='failed'"
            ).fetchone()[0]
        )
        assert diagnostics[0]["path"] == ["answers", replacement[0]["slots"][0]["id"]]
        assert diagnostics[0]["failed_checks"] == ["novel_scenario"]
        assert not connection.execute(
            "SELECT 1 FROM app_state WHERE key LIKE 'fresh-bank:%'"
        ).fetchone()
    assert issue_prepared(client, course["id"], first, job).status_code == 201


def test_unfinished_fresh_bank_survives_trash_and_is_removed_on_purge(harness, course):
    client, app, provider = harness
    first = open_first(client, course)
    provider.bad_audit = True
    queued = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    assert wait_job(client, queued["id"])["status"] == "failed"
    key = f"fresh-bank:{queued['id']}:{first}"
    with app.state.database.connect() as connection:
        assert connection.execute("SELECT 1 FROM app_state WHERE key=?", (key,)).fetchone()
    assert client.delete(f"/api/courses/{course['id']}").status_code == 204
    assert client.post(f"/api/trash/{course['id']}/restore").status_code == 204
    with app.state.database.connect() as connection:
        assert connection.execute("SELECT 1 FROM app_state WHERE key=?", (key,)).fetchone()
    client.delete(f"/api/courses/{course['id']}")
    assert client.delete(f"/api/trash/{course['id']}").status_code == 204
    with app.state.database.connect() as connection:
        assert not connection.execute("SELECT 1 FROM app_state WHERE key=?", (key,)).fetchone()
