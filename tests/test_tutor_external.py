import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import backend.learning.tutor as learning_tutor
from backend.app import create_app
from backend.config import Settings
from backend.errors import DomainError
from backend.materials import ExternalResearch
from tests.conftest import TEXT, FakeProvider, NoResearch, concept_ids, issue, make_pdf


class References:
    def __init__(self):
        self.calls = []

    async def search(self, query):
        self.calls.append(query)
        return [
            {
                "id": "external-reference",
                "title": "Independent source",
                "kind": "external",
                "url": "https://example.org/research",
                "pages": json.dumps({"1": TEXT}),
                "warning": "External evidence, not uploaded course content.",
            }
        ]


@pytest.fixture
def online(tmp_path):
    provider = FakeProvider()
    app = create_app(
        Settings(data_dir=tmp_path, external_research=True),
        lambda request: provider,
        NoResearch(),
        exclusive=False,
    )
    with TestClient(app, base_url="http://localhost") as client:
        course = client.post(
            "/api/courses",
            files={"file": ("source.pdf", make_pdf())},
            data={"goal": "Learn mechanics"},
        ).json()
        yield client, app, provider, course


def test_tutor_lookup_is_explicit_cited_cached_and_does_not_change_mastery(online):
    client, app, provider, course = online
    first = concept_ids(course)[0]
    client.post(f"/api/concepts/{first}/lesson")
    research = References()
    app.state.tutor_research = research
    provider.citation_source_index = 1
    payload = {
        "text": "Find an independent explanation",
        "client_id": "online-question",
        "web_search": True,
        "search_query": "force acceleration",
    }
    result = client.post(f"/api/concepts/{first}/messages", json=payload)
    assert result.status_code == 200, result.text
    assert result.json()["research"]["status"] == "found"
    assert result.json()["citations"][0]["source_kind"] == "external"
    assert research.calls == ["force acceleration"]
    assert client.post(f"/api/concepts/{first}/messages", json=payload).status_code == 200
    assert len(research.calls) == 1
    assert client.get("/api/sources/external-reference/evidence?page=1").status_code == 200
    assert client.get(f"/api/concepts/{first}/conversation").json()["messages"][0]["research"][
        "requested"
    ]
    with app.state.database.connect() as c:
        row = c.execute(
            "SELECT mastered,next_review_at,failed_questions FROM concepts WHERE id=?", (first,)
        ).fetchone()
        assert tuple(row) == (0, None, "[]")
    provider.citation_source_index = 0  # Fresh tests use the published lesson evidence.
    attempt = issue(client, course["id"], first)
    assert (
        client.post(
            f"/api/concepts/{first}/messages", json={**payload, "client_id": "during-test"}
        ).status_code
        == 423
    )
    client.post(f"/api/exams/{attempt['id']}/leave")


def test_external_lookup_respects_configuration_and_locked_lessons(online):
    client, app, provider, course = online
    first, locked = concept_ids(course)
    research = References()
    app.state.tutor_research = research
    assert (
        client.post(
            f"/api/concepts/{locked}/messages",
            json={"text": "Search", "web_search": True, "search_query": "public topic"},
        ).status_code
        == 403
    )
    assert not research.calls
    with pytest.raises(DomainError, match="disabled"):
        asyncio.run(
            learning_tutor.reply(
                app.state.database,
                lambda: provider,
                first,
                "Question",
                web_search=True,
                search_query="topic",
                research=research,
                external_enabled=False,
            )
        )
    assert not research.calls


def test_lookup_uses_fixed_apis_and_stores_plain_abstracts(monkeypatch):
    requested = []

    def respond(request):
        requested.append(str(request.url))
        if "wikipedia.org" in request.url.host:
            return httpx.Response(200, json={"query": {"pages": {}}})
        assert request.url.host == "www.ebi.ac.uk"
        assert request.url.params["resultType"] == "core"
        return httpx.Response(
            200,
            json={
                "resultList": {
                    "result": [
                        {
                            "id": "1234",
                            "source": "MED",
                            "title": "Study",
                            "abstractText": "<p>" + TEXT + " Additional evidence.</p>",
                        }
                    ]
                }
            },
        )

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs),
    )
    sources = asyncio.run(ExternalResearch().search("force"))
    assert len(sources) == 1 and sources[0]["url"] == "https://europepmc.org/article/MED/1234"
    assert "<p>" not in sources[0]["pages"]
    assert len(requested) == 3


def test_queued_tutor_lookup_and_no_result_fallback(online):
    from tests.test_section_one import wait_job

    client, app, provider, course = online
    first = concept_ids(course)[0]
    client.post(f"/api/concepts/{first}/lesson")
    research = References()
    app.state.tutor_research = research
    provider.citation_source_index = 1
    job = client.post(
        f"/api/jobs/tutor/{first}",
        json={"text": "Look up context", "web_search": True, "search_query": "public keywords"},
    ).json()
    assert wait_job(client, job["id"])["status"] == "succeeded"
    assert research.calls == ["public keywords"]

    class Unavailable:
        async def search(self, query):
            raise httpx.ConnectError("Service unavailable")

    app.state.tutor_research = Unavailable()
    provider.citation_source_index = 0
    reply = client.post(
        f"/api/concepts/{first}/messages",
        json={
            "text": "Try another source",
            "web_search": True,
            "search_query": "other public keywords",
        },
    )
    assert reply.status_code == 200, reply.text
    assert reply.json()["research"]["status"] == "no_results"
    assert reply.json()["research"]["sources"] == []
