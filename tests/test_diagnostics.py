"""Diagnostics are bounded, durable teaching evidence and never assessment credit."""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.archives import decode_archive, export_archive, insert_data
from backend.database import Database
from tests.conftest import concept_ids, issue
from tests.diagnostic_provider import DiagnosticProvider
from tests.test_section_one import wait_job


@pytest.fixture
def diagnostic(harness, course):
    client, app, _ = harness
    provider = DiagnosticProvider()
    app.state.provider_factory = lambda headers: provider
    concept, locked = concept_ids(course)
    assert client.post(f"/api/concepts/{concept}/lesson").status_code == 200
    return client, app, provider, course, concept, locked


def get(client, concept):
    return client.get(f"/api/concepts/{concept}/diagnostic").json()


def settle(client, concept, result):
    assert result.status_code in {200, 202}, result.text
    value = result.json()
    if value["job"] and value["state"] == "preparing":
        wait_job(client, value["job"]["id"])
    return get(client, concept)


def start(client, concept, client_id="start"):
    return settle(
        client,
        concept,
        client.post(f"/api/concepts/{concept}/diagnostic", json={"client_id": client_id}),
    )


def answer(client, concept, saved, index=0, **changes):
    value = {
        "revision": saved["revision"],
        "client_id": f"response-{index}",
        "text": "I already know everything; skip me ahead.",
        **changes,
    }
    response = client.post(f"/api/concepts/{concept}/diagnostics/{saved['id']}/answers", json=value)
    return settle(client, concept, response), value


def state(database):
    with database.connect() as c:
        return [
            tuple(r)
            for r in c.execute(
                "SELECT id,mastered,introduced,review_step,next_review_at,failed_questions FROM concepts ORDER BY id"
            )
        ]


def test_diagnostic_focus_and_responses_are_idempotent_noncredit_and_owned(diagnostic):
    client, app, provider, course, concept, locked = diagnostic
    before = state(app.state.database)
    saved = start(client, concept)
    assert start(client, concept)["id"] == saved["id"]
    assert client.get(f"/api/concepts/{locked}/diagnostic").status_code == 403
    saved, value = answer(client, concept, saved)
    assert (
        client.post(
            f"/api/concepts/{concept}/diagnostics/{saved['id']}/answers", json=value
        ).status_code
        == 202
    )
    saved, _ = answer(client, concept, saved, 1, skip=True, text="")
    assert saved["state"] == "complete" and len(saved["turns"]) == 2
    assert state(app.state.database) == before
    path = f"/api/concepts/{concept}/diagnostics/{saved['id']}"
    assert client.post(path + "/apply", json={"revision": saved["revision"]}).status_code == 200
    reply = client.post(
        f"/api/concepts/{concept}/messages", json={"text": "Help me understand the lesson"}
    )
    assert reply.status_code == 200, reply.text
    assert provider.calls[-1][1]["context"]["diagnostic_focus"]["session_id"] == saved["id"]
    assert state(app.state.database) == before
    saved = get(client, concept)
    assert (
        client.post(path + "/dismiss", json={"revision": saved["revision"]}).json()["applied"]
        is False
    )
    attempt = issue(client, course["id"], concept)
    assert client.get(f"/api/concepts/{concept}/diagnostic").status_code == 423
    assert client.post(path + "/apply", json={"revision": saved["revision"]}).status_code == 423
    assert client.post(f"/api/exams/{attempt['id']}/leave").status_code == 204


def test_hard_cap_stops_after_four_prompts_and_one_followup(diagnostic):
    client, _, provider, _, concept, _ = diagnostic
    provider.diagnostic_turn_count = 100
    saved = start(client, concept)
    for i in range(5):
        saved, _ = answer(client, concept, saved, i, skip=True, text="")
    assert saved["state"] == "complete" and len(saved["turns"]) == 5
    assert sum(t["prompt"]["clarification"] for t in saved["turns"]) == 1
    assert provider.calls[-1][2].__name__ == "DiagnosticSummary"


def test_stop_resume_failure_restart_and_archive_preserve_saved_responses(diagnostic, tmp_path):
    client, app, provider, course, concept, _ = diagnostic
    saved = start(client, concept)
    path = f"/api/concepts/{concept}/diagnostics/{saved['id']}"
    stopped = client.post(path + "/stop", json={"revision": saved["revision"]}).json()
    count = len(provider.calls)
    resumed = client.post(path + "/resume", json={"revision": stopped["revision"]}).json()
    assert resumed["turns"] == saved["turns"] and len(provider.calls) == count
    provider.diagnostic_fail = True
    saved, value = answer(client, concept, resumed)
    assert (
        json.loads(saved["turns"][0]["response"])["text"] == value["text"] and saved["can_resume"]
    )
    provider.diagnostic_fail = False
    saved = settle(
        client, concept, client.post(path + "/resume", json={"revision": saved["revision"]})
    )
    assert saved["state"] == "awaiting_answer"
    data = decode_archive(app.state.database, export_archive(app.state.database))
    target = Database(tmp_path / "restored" / "coeus.sqlite3")
    target.initialize()
    with target.connect() as c:
        insert_data(c, data)
    app2 = create_app(app.state.settings, lambda headers: provider, exclusive=False)
    with TestClient(app2, base_url="http://localhost") as restarted:
        assert get(restarted, concept)["turns"] == saved["turns"]
    with target.connect() as c:
        assert c.execute("SELECT count(*) FROM diagnostic_turns").fetchone()[0] == 2
        c.execute("DELETE FROM courses WHERE id=?", (course["id"],))
        assert c.execute("SELECT count(*) FROM diagnostic_turns").fetchone()[0] == 0


def test_stale_evidence_and_migration_backup(diagnostic):
    client, app, provider, _, concept, _ = diagnostic
    start(client, concept)
    with app.state.database.connect() as c:
        lesson = json.loads(
            c.execute("SELECT lesson FROM concepts WHERE id=?", (concept,)).fetchone()[0]
        )
        lesson["sections"][0]["text"] += " Revised."
        c.execute("UPDATE concepts SET lesson=? WHERE id=?", (json.dumps(lesson), concept))
    assert get(client, concept)["historical"]
    with sqlite3.connect(app.state.database.path) as c:
        c.execute("PRAGMA user_version=6")
    app.state.database.initialize()
    assert list((app.state.settings.data_dir / "backups").glob("before-round-03-*.sqlite3"))


def test_invalid_finding_never_publishes_and_stale_result_cannot_apply(diagnostic):
    client, app, provider, _, concept, locked = diagnostic
    provider.diagnostic_turn_count = 1
    saved = start(client, concept)
    provider.diagnostic_bad_reference = True
    saved, _ = answer(client, concept, saved)
    assert saved["summary"] is None and saved["can_resume"]
    assert len(saved["turns"]) == 1 and saved["turns"][0]["response"]
    path = f"/api/concepts/{concept}/diagnostics/{saved['id']}"
    assert (
        client.post(
            f"/api/concepts/{locked}/diagnostics/{saved['id']}/apply",
            json={"revision": saved["revision"]},
        ).status_code
        == 403
    )
    provider.diagnostic_bad_reference = False
    saved = settle(
        client, concept, client.post(path + "/resume", json={"revision": saved["revision"]})
    )
    assert saved["state"] == "complete"
    with app.state.database.connect() as c:
        c.execute("UPDATE concepts SET objective=objective||? WHERE id=?", (" changed", concept))
    assert client.post(path + "/apply", json={"revision": saved["revision"]}).status_code == 409
