import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from backend.app import create_app
from backend.config import Settings
from backend.src.errors import DomainError
from backend.src.providers import HTTPProvider, ProviderConfig
from backend.src.sources import extract_pdf, validate_citations
from tests.conftest import TEXT, FakeProvider, NoResearch, concept_ids, issue, make_pdf, submission


@pytest.mark.parametrize("found", [False, True])
def test_external_evidence_survives_tutoring_and_remediation(tmp_path, found):
    class EvidenceResearch:
        async def search(self, query):
            return [
                {
                    "id": "external-source",
                    "title": "Mechanics external evidence",
                    "kind": "external",
                    "url": "https://en.wikipedia.org/w/index.php?oldid=123",
                    "pages": json.dumps({"1": TEXT}),
                    "warning": "Supplementary evidence",
                }
            ]

    provider = FakeProvider()
    provider.citation_source_index = -1
    app = create_app(
        Settings(data_dir=tmp_path, external_research=True),
        lambda request: provider,
        EvidenceResearch() if found else NoResearch(),
    )
    with TestClient(app, base_url="http://localhost") as client:
        course = client.post("/api/courses", files={"file": ("source.pdf", make_pdf())}).json()
        first, _ = concept_ids(course)
        lesson = client.post(f"/api/concepts/{first}/lesson").json()
        if found:
            assert lesson["sections"][0]["citations"][0]["source_id"] == "external-source"
            assert client.get("/api/sources/external-source").json()["url"].endswith("oldid=123")
        else:
            assert "External research returned no evidence" in lesson["warnings"][0]
        assert (
            client.post(f"/api/concepts/{first}/messages", json={"text": "Why?"}).status_code == 200
        )
        attempt = issue(client, course["id"], first)
        assert (
            client.post(
                f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0)
            ).status_code
            == 200
        )
        assert "remediation" in client.post(f"/api/concepts/{first}/lesson").json()


def test_pdf_extraction_rejects_bad_encrypted_scanned_and_oversized_content(tmp_path):
    settings = Settings(data_dir=tmp_path)
    assert TEXT in extract_pdf(make_pdf(), settings)["1"]
    for data in [b"not a PDF", b"%PDF-broken", make_pdf(encrypted=True), make_pdf(blank=True)]:
        with pytest.raises(DomainError):
            extract_pdf(data, settings)
    with pytest.raises(DomainError, match="too much text"):
        extract_pdf(make_pdf(), Settings(data_dir=tmp_path, max_source_chars=10))


def test_invalid_citation_is_rejected_without_saving_lesson(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    provider.bad_citation = True
    response = client.post(f"/api/concepts/{first}/lesson")
    assert response.status_code == 502
    with app.state.database.connect() as connection:
        concept = connection.execute("SELECT * FROM concepts WHERE id = ?", (first,)).fetchone()
        assert concept["lesson"] is None
        assert not concept["introduced"]
    provider.bad_citation = False
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    provider.bad_citation = True
    assert (
        client.post(f"/api/concepts/{first}/messages", json={"text": "Explain force"}).status_code
        == 502
    )
    saved = client.get(f"/api/concepts/{first}/messages").json()
    assert len(saved) == 1 and saved[0]["role"] == "user" and saved[0]["status"] == "failed"


def test_pdf_or_provider_failure_does_not_create_partial_course(harness):
    client, _, provider = harness
    response = client.post("/api/courses", files={"file": ("bad.pdf", b"bad")})
    assert response.status_code == 400
    assert not provider.calls
    provider.fail = True
    assert client.post("/api/courses", files={"file": ("good.pdf", make_pdf())}).status_code == 502
    assert client.get("/api/courses").json() == []


def test_blind_assessment_audit_rejects_conflicting_keys(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    provider.bad_audit = True
    response = client.post(f"/api/concepts/{first}/lesson")
    assert response.status_code == 502
    assert "conflicting answer key" in response.json()["detail"]
    _, prompt, _ = provider.calls[-1]
    assert "correct_option_ids" not in json.dumps(prompt["questions"])
    with app.state.database.connect() as connection:
        assert (
            connection.execute("SELECT lesson FROM concepts WHERE id = ?", (first,)).fetchone()[0]
            is None
        )
    provider.bad_audit = False
    lesson = client.post(f"/api/concepts/{first}/lesson")
    assert lesson.status_code == 200
    assert "assessment_audit" not in lesson.json()


def test_citation_validation_checks_source_page_and_quote():
    sources = [{"id": "s1", "pages": json.dumps({"1": "Net force changes motion."})}]
    validate_citations(
        {"citations": [{"source_id": "s1", "page": 1, "quote": "Net force changes motion."}]},
        sources,
    )
    for citation in [
        {"source_id": "absent", "page": 1, "quote": "Net force changes motion."},
        {"source_id": "s1", "page": 2, "quote": "Net force changes motion."},
        {"source_id": "s1", "page": 1, "quote": "Net force never changes motion."},
    ]:
        with pytest.raises(DomainError):
            validate_citations({"citations": [citation]}, sources)


class StructuredReply(BaseModel):
    text: str


@pytest.mark.parametrize("provider", ["openai", "deepseek", "anthropic", "compatible"])
def test_provider_request_and_response_contracts(provider):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["model"] == "test-model"
        if provider == "anthropic":
            assert request.url.path == "/v1/messages"
            assert request.headers["x-api-key"] == "test-secret"
            assert "JSON Schema" in payload["system"]
            assert payload["messages"][0]["role"] == "user"
            return httpx.Response(
                200,
                json={
                    "stop_reason": "end_turn",
                    "content": [{"type": "text", "text": '{"text":"hello"}'}],
                },
            )
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer test-secret"
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["messages"][0]["role"] == "system"
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": '{"text":"hello"}'}}]
            },
        )

    client = HTTPProvider(
        ProviderConfig(provider, "test-model", "test-secret", "http://localhost:11434/v1"),
        httpx.MockTransport(handler),
    )
    assert asyncio.run(client.generate("System", "Prompt", StructuredReply)).text == "hello"


def test_provider_repairs_schema_failure_once():
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        content = "invalid JSON" if len(calls) == 1 else '{"text":"repaired"}'
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        )

    provider = HTTPProvider(ProviderConfig("openai", "model", "key"), httpx.MockTransport(handler))
    assert asyncio.run(provider.generate("System", "Prompt", StructuredReply)).text == "repaired"
    assert len(calls) == 2
    assert calls[-1]["messages"][-1]["role"] == "user"


def test_provider_errors_do_not_expose_provider_body_or_key():
    def handler(request):
        return httpx.Response(401, text="test-secret and private source content")

    provider = HTTPProvider(
        ProviderConfig("deepseek", "model", "test-secret"), httpx.MockTransport(handler)
    )
    with pytest.raises(DomainError) as error:
        asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    assert "HTTP 401" in str(error.value)
    assert "test-secret" not in str(error.value)
    assert "private source" not in str(error.value)


def test_deepseek_brand_name_is_rejected_before_an_api_request():
    with pytest.raises(DomainError, match="provider name, not an API model ID"):
        HTTPProvider(ProviderConfig("deepseek", "Deepseek", "valid-key"))


def test_deepseek_default_does_not_inherit_an_openai_model(monkeypatch):
    monkeypatch.setenv("COEUS_PROVIDER", "openai")
    monkeypatch.setenv("COEUS_MODEL", "an-openai-model")
    config = ProviderConfig.from_headers({"x-ai-provider": "deepseek"})
    assert config.model == "deepseek-flash"
    explicit = ProviderConfig.from_headers(
        {"x-ai-provider": "deepseek", "x-ai-model": "deepseek-v4-pro"}
    )
    assert explicit.model == "deepseek-v4-pro"
    assert ProviderConfig.from_headers({}).model == "an-openai-model"


@pytest.mark.parametrize(
    "status,error,expected",
    [
        (400, {"message": "Model Not Exist"}, "rejected the model ID"),
        (400, {"param": "model", "message": "bad value"}, "deepseek-flash"),
        (400, {"message": "maximum context length exceeded"}, "context limit"),
        (400, {"message": "unsupported response_format"}, "rejected JSON-object output"),
        (400, {"message": "invalid messages"}, "conversation format"),
        (400, {"message": "unknown error"}, "does not by itself mean the API key is invalid"),
        (401, {}, "rejected the API key"),
        (402, {}, "insufficient account balance"),
        (429, {}, "rate limit"),
    ],
)
def test_actionable_provider_diagnostics_never_echo_private_text(status, error, expected):
    error["message"] = error.get("message", "") + " secret-key PRIVATE_PDF_EXTRACT"

    def handler(request):
        return httpx.Response(status, json={"error": error})

    provider = HTTPProvider(
        ProviderConfig("deepseek", "deepseek-flash", "secret-key"), httpx.MockTransport(handler)
    )
    with pytest.raises(DomainError) as failure:
        asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    assert expected in str(failure.value)
    assert "secret-key" not in str(failure.value)
    assert "PRIVATE_PDF_EXTRACT" not in str(failure.value)


def test_config_includes_deepseek_model_suggestions(harness):
    client, _, _ = harness
    assert client.get("/api/config").json()["model_suggestions"]["deepseek"] == [
        "deepseek-flash",
        "deepseek-v4-pro",
    ]


def test_custom_endpoint_never_inherits_vendor_secret(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "private-openai-key")
    monkeypatch.delenv("COEUS_API_KEY", raising=False)
    config = ProviderConfig.from_headers(
        {
            "x-ai-provider": "compatible",
            "x-ai-model": "local",
            "x-ai-base-url": "http://localhost:11434/v1",
        }
    )
    assert config.api_key == ""
    HTTPProvider(config)
    with pytest.raises(DomainError, match="HTTPS"):
        HTTPProvider(ProviderConfig("compatible", "local", "", "http://remote.example/v1"))


def test_reject_cross_origin_and_rebound_host(harness):
    client, _, _ = harness
    assert (
        client.post("/api/courses", headers={"Origin": "https://unrelated.example"}).status_code
        == 403
    )
    assert client.get("/api/courses", headers={"Host": "unrelated.example"}).status_code == 400
    assert client.get("/api/courses", headers={"Origin": "http://localhost"}).status_code == 200
    page = client.get("/")
    assert page.status_code == 200
    assert "Coeus" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/openapi.json").status_code == 200
