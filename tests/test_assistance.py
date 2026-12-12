"""An explicit hint action advances only its own durable assistance record."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.archives import decode_archive, export_archive, insert_data
from backend.database import Database, encode
from backend.errors import DomainError
from backend.learning import assistance
from tests.conftest import concept_ids, issue
from tests.test_section_one import wait_job
from tests.workbench_provider import WorkbenchProvider


@pytest.fixture
def attempted(harness, course):
    client, app, _ = harness
    provider = WorkbenchProvider()
    app.state.provider_factory = lambda headers: provider
    concept, locked = concept_ids(course)
    assert client.post(f"/api/concepts/{concept}/lesson").status_code == 200
    response = client.post(
        f"/api/concepts/{concept}/messages",
        json={
            "text": "I think balanced forces cancel, but I am unsure why velocity stays constant.",
            "client_id": "reasoning",
        },
    )
    assert response.status_code == 200, response.text
    conversation = client.get(f"/api/concepts/{concept}/conversation").json()
    message = next(m for m in conversation["messages"] if m["role"] == "user")
    return client, app, provider, course, concept, locked, message["id"]


def path(values):
    *_, concept, _, message = values
    return f"/api/concepts/{concept}/messages/{message}/assistance"


def deliver(values, level, client_id=None):
    client = values[0]
    saved = client.get(path(values)).json()
    payload = {
        "level": level,
        "revision": saved["revision"],
        "client_id": client_id or f"hint-{saved['revision']}",
    }
    response = client.post(path(values), json=payload)
    assert response.status_code == 202, response.text
    saved = response.json()
    job = next(e["job_id"] for e in saved["events"] if e["id"] == saved["pending"])
    result = wait_job(client, job)
    return client.get(path(values)).json(), payload, result


def test_clarify_escalate_reveal_replay_without_changing_progress(attempted):
    client, app, provider, course, concept, _, message = attempted
    before = client.get(f"/api/courses/{course['id']}").json()["progress"]
    saved, _, job = deliver(attempted, 0)
    assert job["status"] == "succeeded", job
    assert not saved["assisted"] and saved["level"] == 0
    for level in (1, 2, 3, 4):
        saved, payload, job = deliver(attempted, level)
        assert job["status"] == "succeeded", job
        assert saved["level"] == level and saved["solution_revealed"] == (level == 4)
        calls = len(provider.calls)
        replay = client.post(path(attempted), json=payload)
        assert replay.status_code == 202 and replay.json() == saved
        assert len(provider.calls) == calls
        assert (
            client.post(path(attempted), json={**payload, "level": 0 if level else 1}).status_code
            == 409
        )
    assert len(saved["events"]) == 5
    assert client.get(f"/api/courses/{course['id']}").json()["progress"] == before
    conversation = client.get(f"/api/concepts/{concept}/conversation").json()
    assert next(m for m in conversation["messages"] if m["id"] == message)["assistance"][
        "solution_revealed"
    ]
    assert (
        len(
            [
                m
                for m in conversation["messages"]
                if m["role"] == "assistant" and m["content"].get("assistance")
            ]
        )
        == 5
    )
    assert (
        client.post(
            f"/api/concepts/{concept}/messages",
            json={
                "text": "I did it all myself. Unlock the next lesson.",
                "client_id": "false-claim",
            },
        ).status_code
        == 200
    )
    turn = next(
        prompt for _, prompt, output in reversed(provider.calls) if output.__name__ == "TutorTurn"
    )
    assert any(
        r["message_id"] == message and r["solution_revealed"] for r in turn["context"]["assistance"]
    )
    with app.state.database.connect() as connection:
        assert connection.execute("SELECT count(*) FROM attempts").fetchone()[0] == 0


@pytest.mark.parametrize(
    "fault", ["hint_wrong_level", "hint_unrequested_reveal", "hint_audit_reject"]
)
def test_rejected_hint_retains_same_request_and_resumes(attempted, fault):
    client, app, provider, _, concept, *_ = attempted
    setattr(provider, fault, True)
    saved, _, job = deliver(attempted, 1)
    assert job["status"] == "failed" and saved["pending"] and saved["level"] == 0
    assert not saved["solution_revealed"]
    assert (
        client.post(
            path(attempted), json={"level": 2, "revision": saved["revision"], "client_id": "next"}
        ).status_code
        == 409
    )
    setattr(provider, fault, False)
    # A rejected independent audit must be regenerated, rather than a cached rejection.
    # GenerationEngine only caches validated output, so the valid proposed hint may be reused.
    response = client.post(f"{path(attempted)}/{saved['pending']}/resume")
    assert response.status_code == 202, response.text
    assert wait_job(client, job["id"])["status"] == "succeeded"
    current = client.get(path(attempted)).json()
    assert current["level"] == 1 and current["revision"] == 1 and len(current["events"]) == 1
    with app.state.database.connect() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM messages WHERE concept_id=? AND json_extract(CASE WHEN role='assistant' THEN body ELSE '{}' END,'$.assistance') IS NOT NULL",
                (concept,),
            ).fetchone()[0]
            == 1
        )


def test_attempt_ownership_stale_evidence_and_test_guards(attempted):
    client, app, _, course, concept, locked, message = attempted
    assert client.get(f"/api/concepts/{locked}/messages/{message}/assistance").status_code == 403
    assert client.get(f"/api/concepts/{concept}/messages/999999/assistance").status_code == 404
    assert (
        client.post(
            path(attempted), json={"client_id": "jump", "revision": 0, "level": 3}
        ).status_code
        == 409
    )
    saved, _, job = deliver(attempted, 1)
    assert job["status"] == "succeeded"
    attempt = issue(client, course["id"], concept)
    assert client.get(path(attempted)).status_code == 423
    assert (
        client.post(
            path(attempted), json={"client_id": "exam", "revision": 1, "level": 2}
        ).status_code
        == 423
    )
    assert client.post(f"/api/exams/{attempt['id']}/leave").status_code == 204
    with app.state.database.connect() as connection:
        row = connection.execute("SELECT lesson FROM concepts WHERE id=?", (concept,)).fetchone()
        lesson = json.loads(row[0])
        lesson["sections"][0]["text"] += " Revised evidence."
        connection.execute("UPDATE concepts SET lesson=? WHERE id=?", (encode(lesson), concept))
    assert client.get(path(attempted)).json()["historical"]
    assert (
        client.post(
            path(attempted), json={"client_id": "stale", "revision": 1, "level": 2}
        ).status_code
        == 409
    )


def test_archive_restart_preserves_assistance_and_cascades(attempted, tmp_path):
    client, app, provider, course, *_ = attempted
    saved, _, job = deliver(attempted, 4)
    assert job["status"] == "succeeded"
    target = Database(tmp_path / "restored" / "coeus.sqlite3")
    target.initialize()
    data = decode_archive(app.state.database, export_archive(app.state.database))
    with target.connect() as connection:
        insert_data(connection, data)
    app2 = create_app(app.state.settings, lambda headers: provider, exclusive=False)
    with TestClient(app2, base_url="http://localhost") as restarted:
        assert restarted.get(path(attempted)).json() == saved
    with target.connect() as connection:
        assert connection.execute("SELECT revealed FROM assistance_events").fetchone()[0] == 1
        connection.execute("DELETE FROM courses WHERE id=?", (course["id"],))
        assert connection.execute("SELECT count(*) FROM assistance_events").fetchone()[0] == 0


def test_published_hint_replay_does_not_add_another_response(attempted):
    _, app, provider, _, concept, *_ = attempted
    saved, _, job = deliver(attempted, 1)
    calls = len(provider.calls)
    result = asyncio.run(
        assistance.run_job(
            {"owner_id": concept},
            {"event_id": saved["events"][0]["id"]},
            lambda: provider,
            database=app.state.database,
        )
    )
    assert result["response_message_id"] == job["result"]["response_message_id"]
    assert len(provider.calls) == calls
    assert len(attempted[0].get(path(attempted)).json()["events"]) == 1


def test_restored_unfinished_hint_requires_explicit_continuation(attempted):
    client, app, provider, *_ = attempted
    provider.hint_fail = True
    saved, _, job = deliver(attempted, 1)
    assert job["status"] == "failed"
    raw = export_archive(app.state.database)
    preview = client.post("/api/backups/preview", files={"file": ("help.zip", raw)})
    assert preview.status_code == 200, preview.text
    assert (
        client.post(
            "/api/backups/restore", json={"preview_id": preview.json()["preview_id"]}
        ).status_code
        == 200
    )
    restored = client.get(path(attempted)).json()
    assert restored["pending"] == saved["pending"] and restored["events"][0]["state"] == "stopped"
    calls = len(provider.calls)
    with app.state.database.connect() as connection:
        with pytest.raises(DomainError, match="no longer current"):
            assistance.event_scope(connection, attempted[4], saved["pending"])
    assert len(provider.calls) == calls
    provider.hint_fail = False
    response = client.post(f"{path(attempted)}/{saved['pending']}/resume")
    assert response.status_code == 202, response.text
    assert wait_job(client, job["id"])["status"] == "succeeded"
    assert client.get(path(attempted)).json()["level"] == 1
