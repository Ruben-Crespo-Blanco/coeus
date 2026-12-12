import asyncio
import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.database import Database
from backend.errors import ContentValidationError, DomainError
from backend.generation.engine import GenerationEngine
from backend.generation.providers import HTTPProvider, ProviderConfig
from backend.materials import source_excerpts, validate_citations
from backend.schemas import CitedText, QuestionBank, Teaching
from tests.conftest import TEXT, concept_ids, make_pdf
from tests.test_sources_and_providers import StructuredReply


def test_excerpt_citations_resolve_exactly_and_invalid_ids_fail():
    source = {"id": "source", "pages": json.dumps({"1": TEXT})}
    excerpt = source_excerpts(source)[0]
    value = {"citations": [{"excerpt_id": excerpt["excerpt_id"]}]}
    validate_citations(value, [source])
    assert value["citations"][0]["quote"] == TEXT
    assert value["citations"][0]["page"] == 1
    with pytest.raises(ContentValidationError):
        validate_citations({"citations": [{"excerpt_id": "invented"}]}, [source])


def test_provider_repairs_specific_schema_errors():
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            content = '{"wrong_field":"private generated text"}'
        else:
            feedback = payload["messages"][-1]["content"]
            assert "text" in feedback and "missing" in feedback
            content = '{"text":"repaired"}'
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        )

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", "key"), httpx.MockTransport(handler)
    )
    assert asyncio.run(provider.generate("System", "Prompt", StructuredReply)).text == "repaired"
    assert len(calls) == 2
    assert calls[0]["thinking"] == {"type": "disabled"}
    assert calls[0]["max_tokens"] == 16000


def test_provider_repairs_citations_before_publication():
    source = {"id": "source", "pages": json.dumps({"1": TEXT})}
    excerpt = source_excerpts(source)[0]
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        citation = (
            {"source_id": "source", "page": 1, "quote": "fabricated quotation"}
            if len(calls) == 1
            else {"excerpt_id": excerpt["excerpt_id"]}
        )
        if len(calls) > 1:
            assert "unverified_quote" in payload["messages"][-1]["content"]
        content = json.dumps({"text": "An explanation.", "citations": [citation]})
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        )

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", "key"), httpx.MockTransport(handler)
    )
    result = asyncio.run(
        provider.generate(
            "System",
            "Prompt",
            CitedText,
            validator=lambda value: validate_citations(value, [source]),
        )
    )
    assert result.citations[0].quote == TEXT
    assert len(calls) == 2


def test_course_upload_and_cached_lessons_reuse_saved_content(harness, course):
    client, _, provider = harness
    calls = len(provider.calls)
    duplicate = client.post(
        "/api/courses", files={"file": ("renamed.pdf", make_pdf())}, data={"goal": course["goal"]}
    )
    assert duplicate.json()["id"] == course["id"]
    assert len(provider.calls) == calls
    first, _ = concept_ids(course)
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    calls = len(provider.calls)
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    assert len(provider.calls) == calls
    memory = client.get("/api/memory").json()
    assert memory["courses"] == 1 and memory["chapters"] == 1 and memory["units"] == 1
    assert memory["lessons"] == 1 and memory["questions"] == 2
    diagnostics = client.get(f"/api/courses/{course['id']}/generations").json()
    assert {item["stage"] for item in diagnostics} == {
        "CoursePlan",
        "Teaching",
        "QuestionBank",
        "AssessmentAudit",
    }
    assert "correct_option_ids" not in json.dumps(diagnostics)


def test_failed_audit_keeps_teaching_across_restart_and_rebuilds_rejected_bank(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    provider.bad_audit = True
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 502
    assert sum(call[2] is Teaching for call in provider.calls) == 1
    assert sum(call[2] is QuestionBank for call in provider.calls) == 1
    provider.bad_audit = False
    restarted = create_app(app.state.settings, lambda request: provider)
    with TestClient(restarted, base_url="http://localhost") as second:
        assert second.post(f"/api/concepts/{first}/lesson").status_code == 200
        assert sum(call[2] is Teaching for call in provider.calls) == 1
        assert sum(call[2] is QuestionBank for call in provider.calls) == 1
        assert sum(call[2].__name__ == "QuestionReplacements" for call in provider.calls) == 2


def test_failed_provider_response_is_saved_privately_with_request_logs(harness):
    client, app, _ = harness
    secret = "secret-api-key"

    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"broken":"PRIVATE_SOURCE_TEXT secret-api-key"}'},
                    }
                ]
            },
        )

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", secret), httpx.MockTransport(handler)
    )
    memory = GenerationEngine(app.state.database, provider, "test-owner")
    with pytest.raises(DomainError, match="Generation reference"):
        asyncio.run(memory.generate("System", "PRIVATE_PROMPT", StructuredReply))
    with app.state.database.connect() as connection:
        generation = connection.execute(
            "SELECT * FROM generations WHERE owner_id = 'test-owner'"
        ).fetchone()
        rows = connection.execute(
            "SELECT * FROM generation_responses WHERE generation_id = ?", (generation["id"],)
        ).fetchall()
        assert len(rows) == 3
        assert all(secret not in row["output"] for row in rows)
        assert generation["status"] == "failed"
    diagnostic = client.get(f"/api/generations/{generation['id']}")
    assert len(diagnostic.json()["attempts"]) == 3
    assert "PRIVATE_SOURCE_TEXT" not in diagnostic.text
    response = client.get("/api/health")
    identifier = response.headers["X-Request-ID"]
    logs = (app.state.settings.data_dir / "logs" / "coeus.jsonl").read_text(encoding="utf-8")
    assert identifier in logs
    for private in (secret, "PRIVATE_PROMPT", "PRIVATE_SOURCE_TEXT"):
        assert private not in logs


def test_model_discovery_returns_ids_and_uses_configured_credentials():
    def handler(request):
        assert request.method == "GET"
        assert str(request.url) == "https://api.deepseek.com/models"
        assert request.headers["authorization"] == "Bearer private-key"
        return httpx.Response(
            200, json={"data": [{"id": "deepseek-flash"}, {"id": "deepseek-v4-pro"}]}
        )

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", "private-key"), httpx.MockTransport(handler)
    )
    assert asyncio.run(provider.list_models()) == ["deepseek-flash", "deepseek-v4-pro"]


def test_existing_database_migration_preserves_saved_learning(harness, course):
    client, app, _ = harness
    path = app.state.database.path
    # Simulate the prior schema before input hashes and retry contexts existed.
    with sqlite3.connect(path) as connection:
        connection.execute("ALTER TABLE courses DROP COLUMN input_hash")
        connection.execute("ALTER TABLE concepts DROP COLUMN generation_context")
    Database(path).initialize()
    assert client.get(f"/api/courses/{course['id']}").status_code == 200
    response = client.post(
        "/api/courses", files={"file": ("source.pdf", make_pdf())}, data={"goal": course["goal"]}
    )
    assert response.json()["id"] == course["id"]
