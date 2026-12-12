"""Role snapshots, private context projections and shared request allowances."""

import asyncio
import json

import httpx
import pytest

from backend.archives import decode_archive, export_archive
from backend.errors import DomainError
from backend.generation.engine import GenerationEngine
from backend.generation.providers import (
    CredentialStore,
    HTTPProvider,
    ProviderConfig,
    resolve_provider,
)
from backend.generation.usage import (
    AggregateAllowance,
    UsageSettings,
    save_aggregate,
    save_settings,
)
from tests.conftest import concept_ids, issue
from tests.test_credentials_and_tutor import TestKeyring
from tests.test_section_one import wait_job
from tests.test_section_three import reply as http_reply
from tests.test_sources_and_providers import StructuredReply
from tests.workbench_provider import WorkbenchProvider


@pytest.fixture
def routed(harness, course):
    client, app, _ = harness
    instances = {}

    def factory(headers):
        model = headers.get("x-ai-model") or "legacy"
        target = (
            headers.get("x-ai-provider") or "compatible",
            model,
            headers.get("x-ai-base-url") or "http://127.0.0.1:1/v1",
        )
        if target not in instances:
            provider = WorkbenchProvider()
            provider.config = ProviderConfig(
                *target[:2], api_key="SYNTHETIC_ROUTE_KEY", base_url=target[2]
            )
            provider.fail = model == "broken"
            provider.hint_fail = model == "broken"
            instances[target] = provider
        return instances[target]

    app.state.provider_factory = factory
    app.state.credentials = CredentialStore(app.state.settings.data_dir, TestKeyring())
    return client, app, course, instances


def select(values, role, model, *, revision=0, base_url="http://127.0.0.1:1/v1", api_key=""):
    response = values[0].put(
        f"/api/model-roles/{role}",
        json={
            "inherit": False,
            "revision": revision,
            "connection": {"provider": "compatible", "model": model, "base_url": base_url},
            "api_key": api_key,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_author_and_blind_checker_use_explicit_routes_without_secrets(routed):
    client, app, course, instances = routed
    select(routed, "authoring", "author")
    select(routed, "checking", "judge")
    concept = concept_ids(course)[0]
    result = client.post(f"/api/concepts/{concept}/lesson")
    assert result.status_code == 200, result.text
    stage_models = {
        output.__name__: key[1]
        for key, provider in instances.items()
        for _, _, output in provider.calls
    }
    assert (
        stage_models["Teaching"] == "legacy"
        and stage_models["QuestionBank"] == "author"
        and stage_models["AssessmentAudit"] == "judge"
    )
    audit = next(
        prompt
        for key, provider in instances.items()
        if key[1] == "judge"
        for _, prompt, output in provider.calls
        if output.__name__ == "AssessmentAudit"
    )
    assert "correct_option_ids" not in json.dumps(
        audit["questions"]
    ) and "explanation" not in json.dumps(audit["questions"])
    with app.state.database.connect() as connection:
        manifests = [
            json.loads(row[0])
            for row in connection.execute(
                "SELECT data FROM request_manifests WHERE json_extract(data,'$.owner_id')=?",
                (concept,),
            )
        ]
    assert {row["role"] for row in manifests} == {"tutoring", "authoring", "checking"}
    assert "SYNTHETIC_ROUTE_KEY" not in json.dumps(manifests)
    assert all(row["estimated_input_tokens"] > 0 for row in manifests)
    assert decode_archive(app.state.database, export_archive(app.state.database))[
        "request_manifests"
    ]


def test_resume_keeps_admitted_routes_until_explicit_revision(routed):
    client, app, course, _ = routed
    concept = concept_ids(course)[0]
    client.post(f"/api/concepts/{concept}/lesson")
    select(routed, "tutoring", "broken")
    queued = client.post(
        f"/api/jobs/tutor/{concept}",
        json={"text": "Why do opposing forces cancel?", "client_id": "route-resume"},
    )
    assert queued.status_code == 202, queued.text
    job = wait_job(client, queued.json()["id"])
    assert job["status"] == "failed"
    select(routed, "tutoring", "working", revision=1)
    assert client.post(f"/api/jobs/{job['id']}/resume").status_code == 200
    same = wait_job(client, job["id"])
    assert same["status"] == "failed"
    assert (
        next(route for route in same["routes"] if route["role"] == "tutoring")["model"] == "broken"
    )
    response = client.post(f"/api/jobs/{job['id']}/resume?use_current=true")
    assert response.status_code == 200, response.text
    changed = wait_job(client, job["id"])
    assert changed["status"] == "succeeded", changed
    assert changed["route_revision"] == 1
    assert (
        next(route for route in changed["routes"] if route["role"] == "tutoring")["model"]
        == "working"
    )
    inspected = client.get(f"/api/jobs/{job['id']}/context").json()
    assert {m["model"] for m in inspected} == {"broken", "working"}


def test_context_matches_saved_history_and_is_denied_during_tests(routed):
    client, app, course, _ = routed
    concept, locked = concept_ids(course)
    client.post(f"/api/concepts/{concept}/lesson")
    for index in range(12):
        assert (
            client.post(
                f"/api/concepts/{concept}/messages",
                json={"text": f"Explain force example {index}.", "client_id": f"history-{index}"},
            ).status_code
            == 200
        )
    inspected = client.get(f"/api/concepts/{concept}/request-context").json()[0]
    assert inspected["role"] == "tutoring" and len(inspected["history"]["message_ids"]) == 20
    assert inspected["history"]["omitted_older_messages"] == 2 and inspected[
        "lesson_section_indexes"
    ] == [0]
    assert (
        inspected["source_spans"][0]["pages"] == [1] and inspected["includes_complete_new_question"]
    )
    with app.state.database.connect() as connection:
        ids = [
            r[0]
            for r in connection.execute(
                "SELECT id FROM messages WHERE concept_id=? AND id<? ORDER BY id DESC LIMIT 20",
                (concept, inspected["history"]["current_message_id"]),
            )
        ]
    assert inspected["history"]["message_ids"] == list(reversed(ids))
    assert "learner_message" not in inspected and "prompt" not in inspected
    assert client.get(f"/api/concepts/{locked}/request-context").status_code == 403
    attempt = issue(client, course["id"], concept)
    assert client.get(f"/api/concepts/{concept}/request-context").status_code == 423
    assert client.get("/api/model-roles").status_code == 423
    assert client.post("/api/model-roles/tutoring/check").status_code == 423
    assert client.get("/api/usage/all-roles").status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")


def test_role_keys_are_endpoint_bound_and_never_part_of_snapshots(routed, monkeypatch):
    client, app, course, _ = routed
    original = "http://127.0.0.1:2/v1"
    changed = "http://127.0.0.1:3/v1"
    select(routed, "tutoring", "local", base_url=original, api_key="ENDPOINT_ONLY_SECRET")
    assert "ENDPOINT_ONLY_SECRET" not in client.get("/api/model-roles").text
    assert app.state.credentials.get("compatible", original) == "ENDPOINT_ONLY_SECRET"
    monkeypatch.delenv("COEUS_BASE_URL", raising=False)
    monkeypatch.delenv("COEUS_API_KEY", raising=False)
    config = resolve_provider(
        app.state.database,
        app.state.credentials,
        {"x-ai-provider": "compatible", "x-ai-model": "local", "x-ai-base-url": changed},
        persist=False,
    )
    assert not config.api_key
    requests = []
    provider = HTTPProvider(
        config,
        httpx.MockTransport(
            lambda request: (
                requests.append(request),
                http_reply(usage={"prompt_tokens": 1, "completion_tokens": 1}),
            )[1]
        ),
    )
    asyncio.run(provider.generate("System", "Prompt", StructuredReply))
    assert "Authorization" not in requests[0].headers
    assert (
        client.put("/api/model-roles/tutoring", json={"inherit": True, "revision": 0}).status_code
        == 409
    )
    assert (
        client.put("/api/model-roles/tutoring", json={"inherit": True, "revision": 1}).status_code
        == 200
    )


def test_private_problem_context_never_exposes_committed_solution(routed):
    client, _, course, _ = routed
    concept = concept_ids(course)[0]
    client.post(f"/api/concepts/{concept}/lesson")
    response = client.post(
        f"/api/concepts/{concept}/practice", json={"kind": "proof", "client_id": "private-context"}
    )
    assert response.status_code == 202, response.text
    job = wait_job(client, response.json()["job_id"])
    assert job["status"] == "succeeded", job
    inspected = client.get(f"/api/jobs/{job['id']}/context")
    assert inspected.status_code == 200
    rows = inspected.json()
    assert rows and all(
        row["private"] and "source_spans" not in row and "history" not in row for row in rows
    )
    assert "COMMITTED-PRACTICE-SOLUTION" not in inspected.text and "rubric" not in inspected.text
    attempt = issue(client, course["id"], concept)
    assert client.get(f"/api/jobs/{job['id']}/context").status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")


def test_shared_allowance_covers_different_connections_and_unknown_usage(harness):
    _, app, _ = harness
    calls = []
    first = ProviderConfig("deepseek", "one", "PRIVATE")
    second = ProviderConfig("openai", "two", "PRIVATE")
    save_aggregate(app.state.database, AggregateAllowance(token_limit=10))

    def provider(config, body):
        return GenerationEngine(
            app.state.database,
            HTTPProvider(
                config, httpx.MockTransport(lambda request: (calls.append(request), body())[1])
            ),
            "owner",
        )

    one = provider(first, lambda: http_reply(usage={"prompt_tokens": 4, "completion_tokens": 8}))
    two = provider(second, lambda: http_reply(usage={"prompt_tokens": 1, "completion_tokens": 1}))
    asyncio.run(one.generate("System", "First", StructuredReply))
    with pytest.raises(DomainError, match="shared token limit"):
        asyncio.run(two.generate("System", "Second", StructuredReply))
    assert len(calls) == 1
    save_aggregate(app.state.database, AggregateAllowance(token_limit=100), reset=True)
    unknown = provider(second, lambda: http_reply())
    asyncio.run(unknown.generate("System", "Unknown", StructuredReply))
    with pytest.raises(DomainError, match="Shared usage is unknown"):
        asyncio.run(one.generate("System", "Third", StructuredReply))
    assert len(calls) == 2


def test_shared_spending_requires_prices_and_records_role_provenance(harness):
    _, app, _ = harness
    config = ProviderConfig("deepseek", "priced", "PRIVATE")
    save_aggregate(app.state.database, AggregateAllowance(spend_limit=1))
    calls = []
    provider = GenerationEngine(
        app.state.database,
        HTTPProvider(
            config,
            httpx.MockTransport(
                lambda request: (
                    calls.append(request),
                    http_reply(usage={"prompt_tokens": 1, "completion_tokens": 1}),
                )[1]
            ),
        ),
        "owner",
    )
    provider.route = {"role": "checking", "role_revision": 2, "route_revision": 3}
    with pytest.raises(DomainError, match="require prices"):
        asyncio.run(provider.generate("System", "No price", StructuredReply))
    assert not calls
    save_settings(app.state.database, config, UsageSettings(input_price=1, output_price=2))
    asyncio.run(provider.generate("System", "Priced", StructuredReply))
    with app.state.database.connect() as connection:
        row = connection.execute(
            "SELECT role,role_revision,route_revision FROM usage_events"
        ).fetchone()
        assert tuple(row) == ("checking", 2, 3)
