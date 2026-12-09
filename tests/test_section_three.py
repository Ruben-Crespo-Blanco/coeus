import asyncio
import io
import json
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.src.errors import DomainError
from backend.src.evidence import quote_span
from backend.src.memory import MemoryProvider
from backend.src.models import GapHypothesis, TutorTurn
from backend.src.providers import HTTPProvider, ProviderConfig
from backend.src.usage import UsageSettings, save_settings, summary
from backend.src.work_context import stream
from tests.conftest import FakeProvider, concept_ids, issue, make_pdf, submission
from tests.test_sources_and_providers import StructuredReply


def open_first(client, course):
    first = concept_ids(course)[0]
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    return first


def test_gaps_preserve_evidence_despite_dispute_and_resolve_only_after_new_success(harness, course):
    client, app, _ = harness
    first = open_first(client, course)
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
    gaps = client.get(f"/api/concepts/{first}/gaps").json()
    assert len(gaps) == 2 and all(g["status"] == "active" for g in gaps)
    assert "correct_option_ids" not in json.dumps(gaps)
    with app.state.database.connect() as c:
        prior = dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone())
    assert (
        client.put(
            f"/api/gaps/{gaps[0]['id']}",
            json={"annotation": "This inference is wrong; I passed", "disputed": True},
        ).status_code
        == 200
    )
    with app.state.database.connect() as c:
        assert dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone()) == prior
    next_attempt = issue(client, course["id"], first)
    assert client.get(f"/api/concepts/{first}/gaps").status_code == 423
    assert (
        client.put(f"/api/gaps/{gaps[0]['id']}", json={"annotation": "erase it"}).status_code == 423
    )
    client.post(f"/api/exams/{next_attempt['id']}/submit", json=submission(next_attempt))
    resolved = client.get(f"/api/concepts/{first}/gaps").json()
    assert all(g["status"] == "resolved" for g in resolved)
    assert any(g["disputed"] and g["annotation"] for g in resolved)
    assert all(any(e["kind"] == "test_success" for e in g["evidence"]) for g in resolved)


def test_teaching_mode_is_saved_for_retry_without_changing_test_policy(harness, course):
    client, app, provider = harness
    first = open_first(client, course)
    provider.fail = True
    body = {"text": "Show me another worked example", "client_id": "mode-test", "mode": "example"}
    assert client.post(f"/api/concepts/{first}/messages", json=body).status_code == 502
    provider.fail = False
    assert (
        client.post(
            f"/api/concepts/{first}/messages", json={**body, "mode": "challenge"}
        ).status_code
        == 200
    )
    assert provider.calls[-1][1]["teaching_mode"] == "example"
    conversation = client.get(f"/api/concepts/{first}/conversation").json()
    assert conversation["messages"][0]["mode"] == "example"
    assert conversation["tutor_state"]["teaching_mode"] == "example"
    attempt = issue(client, course["id"], first)
    assert len(attempt["questions"]) == 2 and attempt["threshold"] == 0.8
    with app.state.database.connect() as c:
        assert not c.execute("SELECT mastered FROM concepts WHERE id=?", (first,)).fetchone()[0]


def test_tutor_can_link_two_evidence_gaps_without_erasing_assessed_errors(
    harness, course, monkeypatch
):
    client, _, provider = harness
    first, second = concept_ids(course)
    open_first(client, course)
    passed = issue(client, course["id"], first)
    client.post(f"/api/exams/{passed['id']}/submit", json=submission(passed))
    client.post(f"/api/concepts/{second}/lesson")
    for concept in (first, second):
        attempt = issue(client, course["id"], concept)
        client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
    original = provider._generate

    async def generate(system, prompt, output):
        value = await original(system, prompt, output)
        if output is TutorTurn:
            data = json.loads(prompt)
            linked = [g["id"] for g in data["context"]["learning_gaps"]]
            value.understanding.hypotheses = [
                GapHypothesis(
                    **{
                        "label": "Confusing force and motion",
                        "explanation": "Related reasoning errors may share this cause.",
                        "related_gap_ids": linked,
                    }
                )
            ]
            return TutorTurn.model_validate(value.model_dump())
        return value

    monkeypatch.setattr(provider, "_generate", generate)
    response = client.post(
        f"/api/concepts/{second}/messages", json={"text": "Explain the common cause"}
    )
    assert response.status_code == 200, response.text
    gaps = client.get(f"/api/concepts/{second}/gaps").json()
    linked = next(g for g in gaps if g["kind"] == "hypothesis")
    assert {e["concept_id"] for e in linked["evidence"] if e["kind"] == "test"} == {first, second}
    assert all(g["status"] == "active" for g in gaps)


def test_review_deferral_preserves_due_dates_and_access(harness, course):
    client, app, _ = harness
    first = open_first(client, course)
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    with app.state.database.connect() as c:
        c.execute("UPDATE concepts SET next_review_at='2000-01-01' WHERE id=?", (first,))
    queue = client.get(f"/api/courses/{course['id']}/review-queue?limit=1").json()
    assert queue["batch"][0]["type"] == "recall"
    assert queue["batch"][0]["next_success_interval_days"] == 3
    client.put(f"/api/concepts/{first}/review-deferral", json={"deferred": True})
    queue = client.get(f"/api/courses/{course['id']}/review-queue").json()
    assert queue["batch"] == [] and queue["deferred"][0]["concept_id"] == first
    with app.state.database.connect() as c:
        row = c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone()
        assert row["mastered"] and row["next_review_at"] == "2000-01-01"
    assert (
        client.get(f"/api/courses/{course['id']}/next").json()["concept_id"]
        == concept_ids(course)[1]
    )
    client.put(f"/api/concepts/{first}/review-deferral", json={"deferred": False})
    assert client.get(f"/api/courses/{course['id']}/next").json()["type"] == "recall"


def test_pdf_context_retention_attachment_and_test_lock(harness, course):
    client, _, _ = harness
    first = open_first(client, course)
    source_id = course["plan"]["source_id"]
    assert client.get(f"/api/sources/{source_id}/pdf").status_code == 404
    wrong = make_pdf("A different document with completely unrelated evidence. " * 3)
    assert (
        client.put(
            f"/api/sources/{source_id}/pdf", files={"file": ("wrong.pdf", wrong)}
        ).status_code
        == 409
    )
    pdf = make_pdf()
    assert (
        client.put(f"/api/sources/{source_id}/pdf", files={"file": ("source.pdf", pdf)}).status_code
        == 200
    )
    response = client.get(
        f"/api/sources/{source_id}/evidence",
        params={"page": 1, "quote": "Forces change the motion of objects."},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["pdf_available"] and data["kind"] == "pdf"
    assert (
        data["text"][data["highlight"]["start"] : data["highlight"]["end"]]
        == "Forces change the motion of objects."
    )
    assert client.get(f"/api/sources/{source_id}/pdf").content == pdf
    assert (
        "sandbox" in client.get(f"/api/sources/{source_id}/pdf").headers["Content-Security-Policy"]
    )
    assert (
        client.get(
            f"/api/sources/{source_id}/evidence", params={"quote": "Made up quotation"}
        ).status_code
        == 400
    )
    attempt = issue(client, course["id"], first)
    assert client.get(f"/api/sources/{source_id}/pdf").status_code == 423
    assert client.get(f"/api/sources/{source_id}/evidence").status_code == 423
    assert client.get(f"/api/courses/{course['id']}/review-queue").status_code == 423
    assert client.get("/api/usage").status_code == 423
    assert client.post("/api/provider-check").status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")


def test_uploaded_only_policy_skips_external_research_and_is_part_of_import_identity(tmp_path):
    class Research:
        async def search(self, query):
            raise AssertionError("Uploaded-only courses must not contact research services")

    provider = FakeProvider()
    app = create_app(
        Settings(data_dir=tmp_path, external_research=True), lambda request: provider, Research()
    )
    with TestClient(app, base_url="http://localhost") as client:
        body = {"goal": "Learn forces", "source_policy": "uploaded_only", "retain_pdf": "true"}
        result = client.post("/api/courses", files={"file": ("demo.pdf", make_pdf())}, data=body)
        assert result.status_code == 201, result.text
        course = result.json()
        first = open_first(client, course)
        assert client.get(f"/api/sources/{course['plan']['source_id']}/pdf").status_code == 200
        other = client.post(
            "/api/courses",
            files={"file": ("demo.pdf", make_pdf())},
            data={**body, "source_policy": "supplement"},
        ).json()
        assert course["id"] != other["id"] and first


@pytest.mark.parametrize(
    "text,quote",
    [("A cafe\u0301\n  with motion.", "café with motion"), ("😀 A ﬁne ‘quote’.", "fine 'quote'")],
)
def test_highlight_projects_normalized_unicode_to_original_context(text, quote):
    span = quote_span(text, quote)
    assert span is not None
    from backend.src.sources import normalize

    assert normalize(text[span["start"] : span["end"]]) == normalize(quote)


def metered(database, handler, config=None):
    config = config or ProviderConfig("deepseek", "test-model", "PRIVATE_KEY")
    return MemoryProvider(
        database, HTTPProvider(config, httpx.MockTransport(handler)), "course-owner"
    ), config


def reply(body='{"text":"ready"}', usage=None):
    data = {"choices": [{"finish_reason": "stop", "message": {"content": body}}]}
    if usage is not None:
        data["usage"] = usage
    return httpx.Response(200, json=data)


def test_usage_budget_checks_each_call_and_cache_hits_do_not_charge(harness):
    _, app, _ = harness
    calls = []

    def handler(request):
        calls.append(request)
        return reply(usage={"prompt_tokens": 4, "completion_tokens": 8})

    provider, config = metered(app.state.database, handler)
    save_settings(
        app.state.database, config, UsageSettings(token_limit=10, input_price=1, output_price=2)
    )
    assert asyncio.run(provider.generate("System", "Prompt", StructuredReply)).text == "ready"
    assert asyncio.run(provider.generate("System", "Prompt", StructuredReply)).text == "ready"
    with pytest.raises(DomainError, match="token limit"):
        asyncio.run(provider.generate("System", "Different", StructuredReply))
    assert len(calls) == 1
    data = summary(app.state.database, config)
    assert data["period"]["input_tokens"] == 4 and data["period"]["output_tokens"] == 8
    assert data["period"]["estimated_cost"] == pytest.approx(0.00002)
    assert "PRIVATE_KEY" not in json.dumps(data)


def test_usage_unknown_blocks_further_capped_calls_and_zero_spend_stops_first_call(harness):
    _, app, _ = harness
    calls = []
    provider, config = metered(
        app.state.database, lambda request: (calls.append(request), reply())[1]
    )
    save_settings(app.state.database, config, UsageSettings(token_limit=100))
    asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    with pytest.raises(DomainError, match="unknown"):
        asyncio.run(provider.generate("System", "Next", StructuredReply))
    assert (
        len(calls) == 1 and summary(app.state.database, config)["period"]["estimated_cost"] is None
    )
    save_settings(
        app.state.database,
        config,
        UsageSettings(spend_limit=0, input_price=1, output_price=1),
        reset=True,
    )
    with pytest.raises(DomainError, match="spending limit"):
        asyncio.run(provider.generate("System", "Stop", StructuredReply))
    assert len(calls) == 1


def test_usage_limit_prevents_a_structured_repair_call(harness):
    _, app, _ = harness
    calls = []

    def handler(request):
        calls.append(request)
        return reply('{"wrong_field":"no text"}', {"prompt_tokens": 30, "completion_tokens": 30})

    provider, config = metered(app.state.database, handler)
    save_settings(app.state.database, config, UsageSettings(token_limit=50))
    with pytest.raises(DomainError, match="token limit"):
        asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    assert len(calls) == 1


@pytest.mark.parametrize("name", ["openai", "deepseek", "anthropic"])
def test_stream_usage_is_recorded_for_all_adapters(harness, name):
    _, app, _ = harness

    def handler(request):
        if name == "anthropic":
            events = [
                {
                    "type": "message_start",
                    "message": {"usage": {"input_tokens": 4, "cache_read_input_tokens": 2}},
                },
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": '{"text":"ready"}'},
                },
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "end_turn"},
                    "usage": {"output_tokens": 8},
                },
            ]
        else:
            events = [
                {"choices": [{"delta": {"content": '{"text":"ready"}'}, "finish_reason": "stop"}]},
                {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 8}},
            ]
        return httpx.Response(
            200,
            text="".join("data: " + json.dumps(e) + "\n\n" for e in events),
            headers={"Content-Type": "text/event-stream"},
        )

    provider, config = metered(app.state.database, handler, ProviderConfig(name, "test", "key"))
    token = stream.set(lambda raw: None)
    try:
        asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    finally:
        stream.reset(token)
    data = summary(app.state.database, config)["period"]
    assert data["output_tokens"] == 8 and data["input_tokens"] == (6 if name == "anthropic" else 4)


def test_archive_restores_learning_assets_without_resetting_local_usage(harness, course):
    client, app, _ = harness
    first = open_first(client, course)
    source_id = course["plan"]["source_id"]
    client.put(f"/api/sources/{source_id}/pdf", files={"file": ("source.pdf", make_pdf())})
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
    raw = client.get("/api/backups/export").content
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        data = json.loads(archive.read("learning.json"))
        assert data["source_assets"] and data["learning_gaps"]
        assert "usage_events" not in data and "usage_settings" not in data
    provider, config = metered(
        app.state.database,
        lambda request: reply(usage={"prompt_tokens": 4, "completion_tokens": 8}),
    )
    asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    preview = client.post("/api/backups/preview", files={"file": ("backup.zip", raw)}).json()
    assert (
        client.post("/api/backups/restore", json={"preview_id": preview["preview_id"]}).status_code
        == 200
    )
    assert summary(app.state.database, config)["period"]["requests"] == 1
    assert client.get(f"/api/sources/{source_id}/pdf").status_code == 200
    assert len(client.get(f"/api/concepts/{first}/gaps").json()) == 2


def test_connection_probe_is_bounded_metered_and_obeys_saved_limits(tmp_path):
    calls = []
    config = ProviderConfig("deepseek", "test-model", "PRIVATE_KEY")

    def handler(request):
        calls.append(request)
        assert json.loads(request.content)["max_tokens"] == 128
        return reply(usage={"prompt_tokens": 4, "completion_tokens": 8})

    app = create_app(
        Settings(data_dir=tmp_path),
        lambda request: HTTPProvider(config, httpx.MockTransport(handler)),
    )
    headers = {"X-AI-Provider": "deepseek", "X-AI-Model": "test-model"}
    with TestClient(app, base_url="http://localhost", headers=headers) as client:
        assert client.post("/api/provider-check").json()["ok"]
        assert client.get("/api/usage").json()["period"]["requests"] == 1
        assert client.put("/api/usage/settings", json={"spend_limit": 1}).status_code == 422
        assert (
            client.put(
                "/api/usage/settings", json={"spend_limit": 0, "input_price": 1, "output_price": 1}
            ).status_code
            == 200
        )
        denied = client.post("/api/provider-check")
        assert denied.status_code == 409 and "capability check failed" in denied.text
        assert len(calls) == 1


def test_bulk_review_deferral_and_return_preserve_the_recall_evidence(harness, course):
    client, app, _ = harness
    first = open_first(client, course)
    attempt = issue(client, course["id"], first)
    client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
    with app.state.database.connect() as c:
        before = dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone())
    assert (
        client.put(
            f"/api/courses/{course['id']}/review-deferrals", json={"deferred": True}
        ).status_code
        == 200
    )
    assert client.get(f"/api/courses/{course['id']}/review-queue").json()["batch"] == []
    assert (
        client.put(
            f"/api/courses/{course['id']}/review-deferrals", json={"deferred": False}
        ).status_code
        == 200
    )
    assert (
        client.get(f"/api/courses/{course['id']}/review-queue").json()["batch"][0]["concept_id"]
        == first
    )
    with app.state.database.connect() as c:
        assert dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone()) == before


def test_usage_currency_changes_require_new_period_and_keep_historical_units(harness):
    _, app, _ = harness
    provider, config = metered(
        app.state.database,
        lambda request: reply(usage={"prompt_tokens": 4, "completion_tokens": 8}),
    )
    save_settings(app.state.database, config, UsageSettings(input_price=1, output_price=1))
    asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    with pytest.raises(DomainError, match="accounting period"):
        save_settings(
            app.state.database, config, UsageSettings(currency="EUR", input_price=1, output_price=1)
        )
    save_settings(
        app.state.database,
        config,
        UsageSettings(currency="EUR", input_price=1, output_price=1),
        reset=True,
    )
    data = summary(app.state.database, config)
    assert data["records"][0]["currency"] == "USD"
    assert data["settings"]["currency"] == "EUR" and data["period"]["requests"] == 0
