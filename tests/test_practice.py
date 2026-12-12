"""Open practice persists working without becoming an assessment authority."""

import base64
import io
import json

import pytest
from PIL import Image

from backend.archives import decode_archive, export_archive, insert_data
from backend.database import Database
from backend.errors import DomainError
from backend.learning.practice_media import normalize_drawing
from tests.conftest import concept_ids, issue
from tests.test_section_one import wait_job
from tests.workbench_provider import WorkbenchProvider


@pytest.fixture
def practice(harness, course):
    client, app, _ = harness
    provider = WorkbenchProvider()
    app.state.provider_factory = lambda headers: provider
    concept, locked = concept_ids(course)
    assert client.post(f"/api/concepts/{concept}/lesson").status_code == 200
    return client, app, provider, course, concept, locked


def begin(values, kind="text", client_id="start"):
    client, _, _, _, concept, _ = values
    response = client.post(
        f"/api/concepts/{concept}/practice", json={"kind": kind, "client_id": client_id}
    )
    assert response.status_code == 202, response.text
    session = response.json()
    job = wait_job(client, session["job_id"])
    assert job["status"] == "succeeded", job
    return client.get(f"/api/practice/{session['id']}").json()


def save(values, session, **work):
    response = values[0].put(
        f"/api/practice/{session['id']}/draft",
        json={"revision": session["revision"], "work": {**session["draft"], **work}},
    )
    assert response.status_code == 200, response.text
    return response.json()


def submit(values, session, client_id="submit"):
    response = values[0].post(
        f"/api/practice/{session['id']}/submissions",
        json={"revision": session["revision"], "client_id": client_id},
    )
    assert response.status_code == 202, response.text
    session = response.json()
    job = wait_job(values[0], session["submissions"][-1]["job_id"])
    return values[0].get(f"/api/practice/{session['id']}").json(), job


def png():
    output = io.BytesIO()
    Image.new("RGB", (80, 60), "white").save(output, "PNG")
    return base64.b64encode(output.getvalue()).decode()


@pytest.mark.parametrize("kind", ["text", "proof", "code", "drawing"])
def test_modalities_commit_private_solution_and_preserve_progress(practice, kind, monkeypatch):
    client, app, provider, course, concept, _ = practice
    before = client.get(f"/api/courses/{course['id']}").json()["progress"]

    def forbidden(*args, **kwargs):
        raise AssertionError("Review-only practice cannot run code")

    monkeypatch.setattr("subprocess.run", forbidden)
    session = begin(practice, kind)
    assert session["state"] == "active" and "solution" not in session and "rubric" not in session
    assert "COMMITTED-PRACTICE-SOLUTION" not in json.dumps(session)
    with app.state.database.connect() as connection:
        committed = connection.execute(
            "SELECT data FROM practice_problems WHERE session_id=?", (session["id"],)
        ).fetchone()[0]
        assert "COMMITTED-PRACTICE-SOLUTION" in committed
    count = len(provider.calls)
    assert begin(practice, kind)["id"] == session["id"] and len(provider.calls) == count
    session = save(
        practice,
        session,
        reasoning="Opposing forces cancel, so the velocity does not change.",
        code="print('EXACT CODE <script>')" if kind == "code" else "",
        drawing=png() if kind == "drawing" else None,
        description="Two equal arrows point in opposite directions." if kind == "drawing" else "",
    )
    saved, job = submit(practice, session)
    assert job["status"] == "succeeded", job
    assert saved["submissions"][0]["feedback"]["outcome"] == "partly_supported"
    assert not saved["submissions"][0]["code_run"] and not saved["submissions"][0]["image_reviewed"]
    assert "COMMITTED-PRACTICE-SOLUTION" not in json.dumps(saved)
    assert client.get(f"/api/courses/{course['id']}").json()["progress"] == before
    feedback_prompt = next(p for _, p, o in provider.calls if o.__name__ == "PracticeFeedback")
    assert "drawing" not in feedback_prompt["work"]
    assert feedback_prompt["work"]["code"] == session["draft"]["code"]
    if kind == "drawing":
        restored = decode_archive(app.state.database, export_archive(app.state.database))
        assert (
            json.loads(restored["practice_submissions"][0]["work"])["drawing"]
            == session["draft"]["drawing"]
        )
    with app.state.database.connect() as connection:
        assert (
            connection.execute(
                "SELECT data FROM practice_problems WHERE session_id=?", (session["id"],)
            ).fetchone()[0]
            == committed
        )
        assert connection.execute("SELECT count(*) FROM attempts").fetchone()[0] == 0
    calls = len(provider.calls)
    replay = client.post(
        f"/api/practice/{session['id']}/submissions",
        json={"revision": session["revision"], "client_id": "submit"},
    )
    assert (
        replay.status_code == 202
        and len(replay.json()["submissions"]) == 1
        and len(provider.calls) == calls
    )


def test_practice_hints_reuse_explicit_levels_and_reveal_state(practice):
    client = practice[0]
    session = save(practice, begin(practice), reasoning="I combined the opposing forces.")
    session, job = submit(practice, session)
    assert job["status"] == "succeeded"
    submission = session["submissions"][0]
    path = f"/api/practice/{session['id']}/submissions/{submission['id']}/help"
    for level in (0, 1, 2, 3, 4):
        response = client.post(
            path, json={"revision": level, "client_id": f"help-{level}", "level": level}
        )
        assert response.status_code == 202, response.text
        job_id = response.json()["submissions"][0]["help"][-1]["job_id"]
        job = wait_job(client, job_id)
        assert job["status"] == "succeeded", job
        current = client.get(f"/api/practice/{session['id']}").json()
        assert current["solution_revealed"] == (level == 4)
        assert ("solution" in current) == (level == 4)
        assert current["submissions"][0]["assisted"] == (level > 0)
    assert "COMMITTED-PRACTICE-SOLUTION" in current["solution"]["text"]
    prompts = [p for _, p, o in practice[2].calls if o.__name__ == "Hint"]
    assert all("committed_solution" not in p for p in prompts[:-1])
    assert "committed_solution" in prompts[-1]


def test_scope_active_test_stale_work_and_private_drawing_validation(practice):
    client, app, _, course, concept, locked = practice
    assert (
        client.post(
            f"/api/concepts/{locked}/practice", json={"kind": "text", "client_id": "locked"}
        ).status_code
        == 403
    )
    session = begin(practice, "drawing")
    path = f"/api/practice/{session['id']}"
    invalid = base64.b64encode(b"<svg onload='alert(1)'/>").decode()
    assert (
        client.put(
            path + "/draft", json={"revision": session["revision"], "work": {"drawing": invalid}}
        ).status_code
        == 400
    )
    session = save(practice, session, drawing=png())
    assert (
        client.post(
            path + "/submissions",
            json={"revision": session["revision"], "client_id": "no-description"},
        ).status_code
        == 400
    )
    attempt = issue(client, course["id"], concept)
    assert client.get(path).status_code == 423
    assert client.get(f"/api/concepts/{concept}/practice").status_code == 423
    assert (
        client.put(
            path + "/draft",
            json={"revision": session["revision"], "work": {"reasoning": "forbidden"}},
        ).status_code
        == 423
    )
    assert (
        client.post(path + "/conclude", json={"revision": session["revision"]}).status_code == 423
    )
    client.post(f"/api/exams/{attempt['id']}/leave")
    with app.state.database.connect() as connection:
        connection.execute(
            "UPDATE concepts SET objective=objective||' Revised.' WHERE id=?", (concept,)
        )
    assert client.get(path).json()["historical"]
    assert (
        client.post(
            path + "/submissions", json={"revision": session["revision"], "client_id": "stale"}
        ).status_code
        == 409
    )


def test_stop_resume_conflict_archive_and_new_problem_history(practice, tmp_path):
    client, app, _, course, concept, _ = practice
    session = save(practice, begin(practice, "proof"), reasoning="First argument draft.")
    path = f"/api/practice/{session['id']}"
    assert (
        client.put(
            path + "/draft", json={"revision": 0, "work": {"reasoning": "Conflicting view."}}
        ).status_code
        == 409
    )
    stopped = client.post(path + "/stop", json={"revision": session["revision"]}).json()
    assert stopped["state"] == "stopped"
    resumed = client.post(path + "/resume", json={"revision": stopped["revision"]}).json()
    assert (
        resumed["state"] == "active"
        and resumed["draft"]["reasoning"] == session["draft"]["reasoning"]
    )
    session, job = submit(practice, resumed)
    assert job["status"] == "succeeded"
    concluded = client.post(path + "/conclude", json={"revision": session["revision"]}).json()
    assert concluded["state"] == "concluded" and concluded["solution_revealed"]
    other = begin(practice, "proof", "new-problem")
    assert other["id"] != session["id"] and not other["solution_revealed"]
    assert len(client.get(f"/api/concepts/{concept}/practice").json()["sessions"]) == 2
    target = Database(tmp_path / "restore" / "coeus.sqlite3")
    target.initialize()
    data = decode_archive(app.state.database, export_archive(app.state.database))
    with target.connect() as connection:
        insert_data(connection, data)
        assert connection.execute("SELECT count(*) FROM practice_submissions").fetchone()[0] == 1
        connection.execute("DELETE FROM courses WHERE id=?", (course["id"],))
        assert connection.execute("SELECT count(*) FROM practice_sessions").fetchone()[0] == 0


def test_rejected_problem_and_failed_feedback_resume_saved_stages(practice):
    client, app, provider, _, concept, _ = practice
    provider.practice_bad_audit = True
    response = client.post(
        f"/api/concepts/{concept}/practice", json={"kind": "text", "client_id": "failed"}
    )
    assert response.status_code == 202, response.text
    session = response.json()
    job = wait_job(client, session["job_id"])
    assert (
        job["status"] == "failed"
        and client.get(f"/api/practice/{session['id']}").json()["problem"] is None
    )
    provider.practice_bad_audit = False
    response = client.post(
        f"/api/practice/{session['id']}/prepare", json={"revision": session["revision"]}
    )
    assert response.status_code == 200, response.text
    assert wait_job(client, job["id"])["status"] == "succeeded"
    session = save(
        practice, client.get(f"/api/practice/{session['id']}").json(), reasoning="My saved attempt."
    )
    provider.practice_feedback_fail = True
    session, job = submit(practice, session)
    assert job["status"] == "failed"
    provider.practice_feedback_fail = False
    submission = session["submissions"][0]
    assert (
        client.post(
            f"/api/practice/{session['id']}/submissions/{submission['id']}/resume"
        ).status_code
        == 202
    )
    assert wait_job(client, job["id"])["status"] == "succeeded"
    assert (
        client.get(f"/api/practice/{session['id']}").json()["submissions"][0]["work"]["reasoning"]
        == "My saved attempt."
    )


def test_drawing_normalization_removes_metadata_and_limits_pixels():
    source = Image.new("RGB", (40, 20), "white")
    exif = source.getexif()
    exif[274] = 6
    exif[305] = "Synthetic private metadata"
    encoded = io.BytesIO()
    source.save(encoded, "JPEG", exif=exif)
    normalized = normalize_drawing(base64.b64encode(encoded.getvalue()).decode())
    with Image.open(io.BytesIO(base64.b64decode(normalized))) as result:
        assert result.format == "PNG" and result.mode == "RGB" and result.size == (20, 40)
        assert not result.getexif() and "Synthetic private metadata" not in str(result.info)
    huge = io.BytesIO()
    Image.new("RGB", (2001, 1)).save(huge, "PNG")
    with pytest.raises(DomainError):
        normalize_drawing(base64.b64encode(huge.getvalue()).decode())
    with pytest.raises(DomainError):
        normalize_drawing(base64.b64encode(b"X" * (2 * 1024 * 1024 + 1)).decode())
