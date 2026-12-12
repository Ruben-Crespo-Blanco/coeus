import asyncio
import json
import threading
import time
from uuid import uuid4

from backend.errors import DomainError
from tests.conftest import concept_ids, submission
from tests.test_fresh_tests import open_first
from tests.test_section_one import wait_job


def wait_preload(client, course_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        jobs = client.get("/api/jobs").json()
        assert not any(j["status"] in {"failed", "blocked"} for j in jobs), jobs
        if jobs and not any(j["status"] in {"queued", "running", "retrying"} for j in jobs):
            return client.get(f"/api/courses/{course_id}/assessments").json()
        time.sleep(0.025)
    raise AssertionError(jobs)


def test_unattempted_test_is_reused_and_visible_without_generation_task_history(harness, course):
    client, app, provider = harness
    first = open_first(client, course)
    job = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    assert wait_job(client, job["id"])["status"] == "succeeded"
    with app.state.database.connect() as connection:
        connection.execute("DELETE FROM jobs WHERE id=?", (job["id"],))
    inventory = client.get(f"/api/courses/{course['id']}/assessments").json()
    saved = next(t for t in inventory["tests"] if t["preparation_id"] == job["id"])
    assert saved["state"] == "ready" and saved["start_allowed"]
    assert "correct_option_ids" not in json.dumps(inventory)
    calls = len(provider.calls)
    response = client.post(f"/api/courses/{course['id']}/tests/start", json={"scope_id": first})
    assert response.status_code == 200, response.text
    attempt = response.json()["attempt"]
    assert len(provider.calls) == calls
    assert client.get("/api/active-exam").json()["id"] == attempt["id"]
    client.post(f"/api/exams/{attempt['id']}/leave")
    inventory = client.get(f"/api/courses/{course['id']}/assessments").json()
    assert inventory["tests"][0]["state"] == "left"


def test_begin_test_queues_once_then_starts_without_a_separate_generate_action(harness, course):
    client, _, provider = harness
    first = open_first(client, course)
    path = f"/api/courses/{course['id']}/tests/start"
    response = client.post(path, json={"scope_id": first}).json()
    assert "job" in response
    assert wait_job(client, response["job"]["id"])["status"] == "succeeded"
    calls = len(provider.calls)
    attempt = client.post(path, json={"scope_id": first}).json()["attempt"]
    assert len(provider.calls) == calls
    assert client.post(path, json={"scope_id": first}).json()["attempt"]["id"] == attempt["id"]


def test_preload_prepares_current_test_and_next_chapter_without_unlocking_it(harness, course):
    client, app, _ = harness
    first, future = concept_ids(course)
    with app.state.database.connect() as connection:
        connection.execute("UPDATE concepts SET chapter_index=1 WHERE id=?", (future,))
    open_first(client, course)
    assert client.post(f"/api/concepts/{first}/preload").status_code == 202
    inventory = wait_preload(client, course["id"])
    assert any(
        t["scope"] == "concept" and t["scope_id"] == first and t["state"] == "ready"
        for t in inventory["tests"]
    )
    assert any(
        t["scope"] == "chapter" and t["state"] == "ready" and not t["start_allowed"]
        for t in inventory["tests"]
    )
    with app.state.database.connect() as connection:
        future_row = connection.execute(
            "SELECT lesson,introduced,mastered FROM concepts WHERE id=?", (future,)
        ).fetchone()
        assert future_row["lesson"] and not future_row["introduced"] and not future_row["mastered"]
    assert client.get(f"/api/concepts/{future}/lesson").status_code == 403
    assert (
        client.post(
            f"/api/concepts/{future}/messages", json={"text": "Show the next lesson"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/courses/{course['id']}/tests/start", json={"scope_id": future}
        ).status_code
        == 403
    )
    assert client.get("/api/active-exam").json() is None


def test_opening_a_preloaded_lesson_reuses_material_and_records_introduction(harness, course):
    client, app, provider = harness
    first, future = concept_ids(course)
    open_first(client, course)
    client.post(f"/api/concepts/{first}/preload")
    wait_preload(client, course["id"])
    attempt = client.post(
        f"/api/courses/{course['id']}/tests/start", json={"scope_id": first}
    ).json()["attempt"]
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    calls = len(provider.calls)
    assert client.get(f"/api/concepts/{future}/lesson").json()["lesson"]
    assert len(provider.calls) == calls
    with app.state.database.connect() as connection:
        assert connection.execute(
            "SELECT introduced FROM concepts WHERE id=?", (future,)
        ).fetchone()[0]


def test_start_pauses_background_work_and_test_isolation_remains_in_effect(harness, course):
    client, _, _ = harness
    first = open_first(client, course)
    job = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    wait_job(client, job["id"])
    client.post(f"/api/concepts/{first}/preload")
    response = client.post(f"/api/courses/{course['id']}/tests/start", json={"scope_id": first})
    assert response.status_code == 200, response.text
    attempt = response.json()["attempt"]
    assert client.get(f"/api/courses/{course['id']}/assessments").status_code == 423
    assert client.post(f"/api/concepts/{first}/preload").status_code == 423
    assert client.get(f"/api/concepts/{first}/lesson").status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")
    wait_preload(client, course["id"])


def test_preload_is_idempotent_and_does_not_spend_on_already_prepared_material(harness, course):
    client, _, provider = harness
    first = open_first(client, course)
    client.post(f"/api/concepts/{first}/preload")
    wait_preload(client, course["id"])
    calls = len(provider.calls)
    client.post(f"/api/concepts/{first}/preload")
    wait_preload(client, course["id"])
    assert len(provider.calls) == calls


def test_ready_test_starts_without_credentials_or_model_access(harness, course, monkeypatch):

    client, app, _ = harness
    first = open_first(client, course)
    job = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    wait_job(client, job["id"])

    def offline(_):
        raise DomainError("No credentials are available")

    monkeypatch.setattr(app.state, "provider_factory", offline)
    response = client.post(f"/api/courses/{course['id']}/tests/start", json={"scope_id": first})
    assert response.status_code == 200, response.text
    assert response.json()["attempt"]["questions"]


def test_inflight_preload_is_not_discarded_when_a_ready_test_starts(harness, course, monkeypatch):
    client, app, provider = harness
    first, future = concept_ids(course)
    open_first(client, course)
    job = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first}).json()
    wait_job(client, job["id"])
    original = provider._generate
    started, release, finished = threading.Event(), threading.Event(), threading.Event()

    async def slow(system, prompt, output):
        if output.__name__ == "Teaching":
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            value = await original(system, prompt, output)
            finished.set()
            return value
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", slow)
    client.post(f"/api/concepts/{first}/preload")
    assert started.wait(3)
    response = client.post(f"/api/courses/{course['id']}/tests/start", json={"scope_id": first})
    assert response.status_code == 200, response.text
    attempt = response.json()["attempt"]
    release.set()
    assert finished.wait(3)
    calls = len(provider.calls)
    time.sleep(0.15)
    assert len(provider.calls) == calls
    with app.state.database.connect() as connection:
        assert (
            connection.execute("SELECT lesson FROM concepts WHERE id=?", (future,)).fetchone()[0]
            is None
        )
    client.post(f"/api/exams/{attempt['id']}/leave")
    wait_preload(client, course["id"])
    with app.state.database.connect() as connection:
        stages = connection.execute(
            "SELECT status FROM generations WHERE owner_id=? AND stage='Teaching'", (future,)
        ).fetchall()
        assert [r[0] for r in stages] == ["validated"]


def test_prefetch_horizon_stops_after_the_next_chapter(harness, course):
    client, app, _ = harness
    first, second = concept_ids(course)
    third = uuid4().hex
    with app.state.database.connect() as connection:
        source = dict(connection.execute("SELECT * FROM concepts WHERE id=?", (second,)).fetchone())
        source.update(id=third, position=2, chapter_index=2, title="Later material")
        connection.execute(
            f"INSERT INTO concepts ({','.join(source)}) VALUES ({','.join('?' for _ in source)})",
            tuple(source.values()),
        )
        connection.execute("UPDATE concepts SET chapter_index=1 WHERE id=?", (second,))
    open_first(client, course)
    client.post(f"/api/concepts/{first}/preload")
    wait_preload(client, course["id"])
    with app.state.database.connect() as connection:
        assert connection.execute("SELECT lesson FROM concepts WHERE id=?", (second,)).fetchone()[0]
        assert (
            connection.execute("SELECT lesson FROM concepts WHERE id=?", (third,)).fetchone()[0]
            is None
        )


def test_cancelled_background_test_is_not_recreated_by_other_preload_completions(
    harness, course, monkeypatch
):
    client, _, provider = harness
    first = open_first(client, course)
    original = provider._generate
    started = threading.Event()
    once = True

    async def hold_first_test(system, prompt, output):
        nonlocal once
        data = json.loads(prompt)
        if once and output.__name__ == "QuestionBank" and data.get("test_preparation"):
            once = False
            started.set()
            await asyncio.sleep(30)
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", hold_first_test)
    client.post(f"/api/concepts/{first}/preload")
    assert started.wait(3)
    current = next(
        j
        for j in client.get("/api/jobs").json()
        if j["kind"] == "exam" and j["status"] == "running"
    )
    assert client.post(f"/api/jobs/{current['id']}/cancel").json()["status"] == "cancelled"
    inventory = wait_preload(client, course["id"])
    assert not any(
        t["scope"] == "concept" and t["scope_id"] == first and t["state"] == "ready"
        for t in inventory["tests"]
    )
    client.post(f"/api/concepts/{first}/preload")
    wait_preload(client, course["id"])
    assert client.get(f"/api/jobs/{current['id']}").json()["status"] == "cancelled"


def test_current_chapter_test_is_prepared_before_work_on_the_next_chapter(
    harness, course, monkeypatch
):
    client, app, provider = harness
    first, second = concept_ids(course)
    third = uuid4().hex
    with app.state.database.connect() as connection:
        source = dict(connection.execute("SELECT * FROM concepts WHERE id=?", (second,)).fetchone())
        source.update(id=third, position=2, chapter_index=1, title="Next chapter material")
        connection.execute(
            f"INSERT INTO concepts ({','.join(source)}) VALUES ({','.join('?' for _ in source)})",
            tuple(source.values()),
        )
    open_first(client, course)
    original = provider._generate
    started, release = threading.Event(), threading.Event()

    async def hold_next(system, prompt, output):
        if (
            output.__name__ == "Teaching"
            and json.loads(prompt)["concept"]["title"] == "Next chapter material"
        ):
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", hold_next)
    client.post(f"/api/concepts/{first}/preload")
    assert started.wait(5)
    inventory = client.get(f"/api/courses/{course['id']}/assessments").json()
    assert any(t["scope"] == "chapter" and t["state"] == "ready" for t in inventory["tests"])
    release.set()
    wait_preload(client, course["id"])


def test_learning_archive_round_trip_keeps_exam_and_prefetch_preparations(harness, course):
    from backend.generation.jobs import JOB_KINDS

    client, app, provider = harness
    first = open_first(client, course)
    client.post(f"/api/concepts/{first}/preload")
    inventory = wait_preload(client, course["id"])
    assert {"exam", "lesson_prefetch"} <= {job["kind"] for job in client.get("/api/jobs").json()}
    assert set(app.state.jobs.handlers) == JOB_KINDS
    exported = client.get("/api/backups/export")
    preview = client.post("/api/backups/preview", files={"file": ("backup.zip", exported.content)})
    assert preview.status_code == 200, preview.text
    restored = client.post(
        "/api/backups/restore", json={"preview_id": preview.json()["preview_id"]}
    )
    assert restored.status_code == 200, restored.text
    current = client.get(f"/api/courses/{course['id']}/assessments").json()
    assert current["tests"] == inventory["tests"]
    calls = len(provider.calls)
    attempt = client.post(
        f"/api/courses/{course['id']}/tests/start", json={"scope_id": first}
    ).json()["attempt"]
    assert len(provider.calls) == calls
    assert attempt["context"] == {
        "course": "Mechanics",
        "path": ["Foundations", "Motion", "Forces"],
    }
    assert client.get("/api/active-exam").json()["context"] == attempt["context"]
    assert "correct_option_ids" not in json.dumps(attempt)
