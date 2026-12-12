import asyncio
import hashlib
import io
import json
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.database import Database
from backend.generation.jobs import text_preview
from backend.generation.providers import HTTPProvider, ProviderConfig
from backend.runtime import stream
from backend.schemas import QuestionBank, Teaching
from tests.conftest import FakeProvider, NoResearch, concept_ids, issue, make_pdf, submission
from tests.test_sources_and_providers import StructuredReply


def wait_job(client, identifier, wanted=None):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        value = client.get(f"/api/jobs/{identifier}").json()
        if value["status"] in (wanted or {"succeeded", "failed", "cancelled", "interrupted"}):
            return value
        time.sleep(0.025)
    pytest.fail(f"Job did not reach expected state: {value}")


def test_chat_reading_and_exam_drafts_survive_restart_without_changing_scores(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    draft = {"text": "My unfinished reasoning", "client_id": "draft-client"}
    assert client.post(f"/api/concepts/{first}/draft", json=draft).status_code == 200
    location = {"course_id": course["id"], "concept_id": first, "scroll": 420}
    assert client.post("/api/session/position", json=location).status_code == 200
    with TestClient(
        create_app(app.state.settings, lambda request: provider), base_url="http://localhost"
    ) as restarted:
        assert restarted.get(f"/api/concepts/{first}/draft").json() == draft
        assert restarted.get("/api/session").json()["scroll"] == 420
        assert restarted.get(f"/api/concepts/{first}/position").json() == location
        attempt = issue(restarted, course["id"], first)
        answers = submission(attempt)["answers"]
        answers[0]["selected_option_ids"] = []
        assert (
            restarted.post(
                f"/api/exams/{attempt['id']}/draft", json={"answers": answers}
            ).status_code
            == 200
        )
        assert restarted.get(f"/api/exams/{attempt['id']}/draft").json()["answers"] == answers
        assert restarted.get(f"/api/concepts/{first}/draft").status_code == 423
        with app.state.database.connect() as connection:
            assert (
                connection.execute(
                    "SELECT submitted_at FROM attempts WHERE id=?", (attempt["id"],)
                ).fetchone()[0]
                is None
            )
            assert not connection.execute(
                "SELECT mastered FROM concepts WHERE id=?", (first,)
            ).fetchone()[0]
        assert restarted.post(
            f"/api/exams/{attempt['id']}/submit", json=submission(attempt)
        ).json()["passed"]
        assert (
            restarted.post(
                f"/api/exams/{attempt['id']}/draft", json={"answers": answers}
            ).status_code
            == 409
        )


def test_draft_rejects_foreign_choices_and_grade_fields(harness, course):
    client, _, _ = harness
    first, second = concept_ids(course)
    assert client.post(f"/api/concepts/{second}/draft", json={"text": "bypass"}).status_code == 403
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    bad = {
        "answers": [
            {"question_id": attempt["questions"][0]["id"], "selected_option_ids": ["foreign"]}
        ]
    }
    assert client.post(f"/api/exams/{attempt['id']}/draft", json=bad).status_code == 400
    assert (
        client.post(
            f"/api/exams/{attempt['id']}/draft", json={"answers": [], "score": 1}
        ).status_code
        == 422
    )


def test_background_course_deduplicates_concurrent_requests_and_survives_refresh(harness):
    client, app, provider = harness
    provider.config = SimpleNamespace(
        provider="deepseek", model="test-model", base_url="", api_key="PRIVATE_KEY"
    )

    def create(_):
        response = client.post(
            "/api/jobs/courses",
            files={"file": ("source.pdf", make_pdf())},
            data={"goal": "Learn mechanics"},
        )
        assert response.status_code == 202
        return response.json()["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        identifiers = list(pool.map(create, range(2)))
    assert identifiers[0] == identifiers[1]
    result = wait_job(client, identifiers[0])
    assert result["status"] == "succeeded", result
    assert client.get(f"/api/courses/{result['result']['course_id']}").status_code == 200
    with app.state.database.connect() as connection:
        row = dict(
            connection.execute("SELECT * FROM jobs WHERE id=?", (identifiers[0],)).fetchone()
        )
        assert "PRIVATE_KEY" not in json.dumps(row)
    assert len(provider.calls) == 1
    events = client.get(f"/api/jobs/{identifiers[0]}/events")
    assert events.status_code == 200 and '"status": "succeeded"' in events.text


def test_job_cancellation_and_explicit_resume_preserve_valid_stages(harness, course, monkeypatch):
    client, _, provider = harness
    first, _ = concept_ids(course)
    started, release = threading.Event(), threading.Event()
    original = provider._generate

    async def blocked(system, prompt, output):
        if output is QuestionBank and not release.is_set():
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.02)
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", blocked)
    queued = client.post(f"/api/jobs/lessons/{first}").json()
    assert started.wait(3)
    assert (
        client.post(f"/api/courses/{course['id']}/exams", json={"scope_id": first}).status_code
        == 409
    )
    cancelled = client.post(f"/api/jobs/{queued['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    release.set()
    assert client.post(f"/api/jobs/{queued['id']}/resume").status_code == 200
    result = wait_job(client, queued["id"])
    assert result["status"] == "succeeded", result
    assert client.get(f"/api/concepts/{first}/lesson").json()["lesson"]
    assert sum(call[2] is Teaching for call in provider.calls) == 1


def test_running_job_continues_automatically_after_shutdown(tmp_path):
    settings = Settings(data_dir=tmp_path, external_research=False)
    provider = FakeProvider()
    started = threading.Event()
    original = provider._generate

    async def slow(system, prompt, output):
        started.set()
        await asyncio.sleep(30)
        return await original(system, prompt, output)

    provider._generate = slow
    with TestClient(
        create_app(settings, lambda request: provider, NoResearch()), base_url="http://localhost"
    ) as client:
        response = client.post(
            "/api/jobs/courses",
            files={"file": ("source.pdf", make_pdf())},
            data={"goal": "Learn mechanics"},
        )
        identifier = response.json()["id"]
        assert started.wait(3)
    provider._generate = original
    with TestClient(
        create_app(settings, lambda request: provider, NoResearch()), base_url="http://localhost"
    ) as client:
        assert wait_job(client, identifier)["status"] == "succeeded"


@pytest.mark.parametrize("provider_name", ["deepseek", "openai", "anthropic"])
def test_provider_streaming_is_provisional_until_structured_validation(provider_name):
    chunks = ['{"text":"Hello', ' learner"}']

    def handler(request):
        assert json.loads(request.content)["stream"]
        if provider_name == "anthropic":
            events = [
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": chunk}}
                for chunk in chunks
            ]
            events.append({"type": "message_delta", "delta": {"stop_reason": "end_turn"}})
        else:
            events = [
                {"choices": [{"delta": {"content": chunk}, "finish_reason": None}]}
                for chunk in chunks
            ]
            events.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        return httpx.Response(
            200,
            text="".join("data: " + json.dumps(event) + "\n\n" for event in events),
            headers={"Content-Type": "text/event-stream"},
        )

    observed = []
    provider = HTTPProvider(
        ProviderConfig(provider_name, "test-model", "key"), httpx.MockTransport(handler)
    )
    token = stream.set(observed.append)
    try:
        reply = asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    finally:
        stream.reset(token)
    assert reply.text == "Hello learner"
    assert text_preview(observed[-1]) == "Hello learner"
    assert text_preview('{"issues":[{"text":"hidden internal text"}],"text":"Hello') == "Hello"


def test_archive_preview_restore_trash_and_credentials_exclusion(harness, course):
    client, app, _ = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    client.post(f"/api/concepts/{first}/messages", json={"text": "Explain force"})
    client.post(f"/api/concepts/{first}/draft", json={"text": "Unsent draft"})
    with app.state.database.connect() as connection:
        connection.execute("INSERT INTO provider_settings VALUES ('deepseek','model','', 'now')")
    exported = client.get("/api/backups/export")
    assert exported.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        data = json.loads(archive.read("learning.json"))
        assert "provider_settings" not in data
        assert data["messages"] and data["drafts"]
    preview = client.post(
        "/api/backups/preview", files={"file": ("backup.zip", exported.content)}
    ).json()
    assert preview["courses"] == 1 and preview["messages"] == 2
    assert client.delete(f"/api/courses/{course['id']}").status_code == 204
    assert client.get("/api/courses").json() == []
    assert client.post(f"/api/trash/{course['id']}/restore").status_code == 204
    assert client.get(f"/api/concepts/{first}/draft").json()["text"] == "Unsent draft"
    client.delete(f"/api/courses/{course['id']}")
    client.delete(f"/api/trash/{course['id']}")
    restored = client.post("/api/backups/restore", json={"preview_id": preview["preview_id"]})
    assert restored.status_code == 200, restored.text
    assert (app.state.settings.data_dir / "backups" / restored.json()["safety_backup"]).is_file()
    assert client.get(f"/api/courses/{course['id']}").status_code == 200
    assert len(client.get(f"/api/concepts/{first}/messages").json()) == 2
    with app.state.database.connect() as connection:
        assert (
            connection.execute(
                "SELECT model FROM provider_settings WHERE provider='deepseek'"
            ).fetchone()[0]
            == "model"
        )


def test_corrupt_archive_and_invalid_references_never_change_library(harness, course):
    client, _, _ = harness
    assert (
        client.post("/api/backups/preview", files={"file": ("bad.zip", b"not zip")}).status_code
        == 400
    )
    original = client.get("/api/backups/export").content
    with zipfile.ZipFile(io.BytesIO(original)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        data = json.loads(archive.read("learning.json"))
    data["concepts"][0]["course_id"] = "missing-parent"
    content = json.dumps(data).encode()
    manifest["sha256"] = hashlib.sha256(content).hexdigest()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("learning.json", content)
        archive.writestr("manifest.json", json.dumps(manifest))
    assert (
        client.post(
            "/api/backups/preview", files={"file": ("broken.zip", buffer.getvalue())}
        ).status_code
        == 400
    )
    assert client.get(f"/api/courses/{course['id']}").status_code == 200


def test_archive_restores_mastery_attempts_and_transcript_into_clean_install(
    harness, course, tmp_path
):
    client, _, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    client.post(f"/api/concepts/{first}/messages", json={"text": "Explain this"})
    attempt = issue(client, course["id"], first)
    result = client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt)).json()
    archive = client.get("/api/backups/export").content
    settings = Settings(data_dir=tmp_path / "fresh", external_research=False)
    with TestClient(
        create_app(settings, lambda request: provider, NoResearch()), base_url="http://localhost"
    ) as fresh:
        preview = fresh.post("/api/backups/preview", files={"file": ("backup.zip", archive)}).json()
        assert fresh.get("/api/courses").json() == []
        assert (
            fresh.post(
                "/api/backups/restore", json={"preview_id": preview["preview_id"]}
            ).status_code
            == 200
        )
        assert fresh.get(f"/api/courses/{course['id']}").json()["progress"][first]["mastered"]
        assert len(fresh.get(f"/api/concepts/{first}/messages").json()) == 2
        with fresh.app.state.database.connect() as connection:
            saved = connection.execute(
                "SELECT result FROM attempts WHERE id=?", (attempt["id"],)
            ).fetchone()
            assert json.loads(saved[0]) == result


def test_compatible_provider_can_return_normal_json_when_stream_requested():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": '{"text":"Hello"}'}}]
            },
        )

    provider = HTTPProvider(
        ProviderConfig("compatible", "test", "", "http://localhost/v1"),
        httpx.MockTransport(handler),
    )
    token = stream.set(lambda text: None)
    try:
        assert asyncio.run(provider.generate("System", "Prompt", StructuredReply)).text == "Hello"
    finally:
        stream.reset(token)
    assert len(calls) == 1


def test_upgrade_takes_a_consistent_pre_migration_snapshot(tmp_path):
    database = Database(tmp_path / "coeus.sqlite3")
    database.initialize()
    with database.connect() as connection:
        connection.execute("PRAGMA user_version=1")
    database.initialize()
    assert list((tmp_path / "backups").glob("before-section-1-*.sqlite3"))


def test_review_flags_recover_and_cannot_reference_other_questions(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    attempt = issue(client, course["id"], first)
    path = f"/api/exams/{attempt['id']}/draft"
    flag = attempt["questions"][0]["id"]
    assert client.post(path, json={"flags": [flag]}).status_code == 200
    with TestClient(
        create_app(app.state.settings, lambda request: provider), base_url="http://localhost"
    ) as restarted:
        assert restarted.get(path).json()["flags"] == [flag]
        assert restarted.post(path, json={"flags": ["not-issued"]}).status_code == 400
        assert restarted.post(path, json={"flags": [flag, flag]}).status_code == 400
        assert restarted.get(path).json()["flags"] == [flag]
        assert restarted.get("/api/active-exam").json()["id"] == attempt["id"]
