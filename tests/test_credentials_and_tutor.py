import json

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.src.credentials import CredentialStore, resolve_provider
from backend.src.database import Database
from backend.src.errors import DomainError
from backend.src.models import TutorTurn
from tests.conftest import NoResearch, concept_ids, issue, submission


class TestKeyring:
    __test__ = False

    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[service, username] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


def test_provider_keys_persist_separately_and_never_appear_in_responses_or_logs(tmp_path):
    settings = Settings(data_dir=tmp_path)
    keyring = TestKeyring()
    store = CredentialStore(tmp_path, keyring)
    app = create_app(settings, credential_store=store)
    with TestClient(app, base_url="http://localhost") as client:
        for provider, model, secret in [
            ("deepseek", "deepseek-flash", "deepseek-private-key"),
            ("openai", "openai-model", "openai-private-key"),
        ]:
            response = client.put(
                f"/api/providers/{provider}/settings", json={"model": model, "api_key": secret}
            )
            assert response.status_code == 200
            assert response.json()["key_saved"]
            assert secret not in response.text
            config = resolve_provider(app.state.database, store, {"x-ai-provider": provider})
            assert config.api_key == secret
            assert config.model == model
        assert client.get("/api/providers/compatible/settings").status_code == 200
        # A settings validation error must not echo the submitted secret.
        too_long = "private-key" * 500
        bad = client.put("/api/providers/deepseek/settings", json={"api_key": too_long})
        assert bad.status_code == 422 and too_long not in bad.text
    restarted_store = CredentialStore(tmp_path, keyring)
    with TestClient(
        create_app(settings, credential_store=restarted_store), base_url="http://localhost"
    ) as client:
        saved = client.get("/api/providers/deepseek/settings").json()
        assert saved["key_saved"] and saved["model"] == "deepseek-flash"
        assert client.delete("/api/providers/deepseek/key").status_code == 204
        assert not client.get("/api/providers/deepseek/settings").json()["key_saved"]
        assert client.get("/api/providers/openai/settings").json()["key_saved"]
    for path in [tmp_path / "coeus.sqlite3", tmp_path / "logs" / "coeus.jsonl"]:
        data = path.read_bytes()
        assert b"deepseek-private-key" not in data and b"openai-private-key" not in data


def test_provided_header_key_is_automatically_saved_and_custom_endpoints_are_isolated(
    tmp_path, monkeypatch
):
    database = Database(tmp_path / "coeus.sqlite3")
    database.initialize()
    store = CredentialStore(tmp_path, TestKeyring())
    first = resolve_provider(
        database,
        store,
        {
            "x-ai-provider": "deepseek",
            "x-ai-model": "deepseek-v4-pro",
            "x-ai-key": "key-from-request",
        },
    )
    assert first.api_key == "key-from-request"
    assert (
        resolve_provider(database, store, {"x-ai-provider": "deepseek"}).api_key
        == "key-from-request"
    )
    monkeypatch.setenv("COEUS_BASE_URL", "https://gateway-one.example/v1")
    monkeypatch.setenv("COEUS_API_KEY", "environment-gateway-key")
    resolve_provider(
        database,
        store,
        {
            "x-ai-provider": "compatible",
            "x-ai-model": "model",
            "x-ai-base-url": "https://gateway-one.example/v1",
            "x-ai-key": "gateway-one-key",
        },
    )
    second = resolve_provider(
        database,
        store,
        {
            "x-ai-provider": "compatible",
            "x-ai-model": "model",
            "x-ai-base-url": "https://gateway-two.example/v1",
        },
    )
    assert second.api_key == ""
    assert (
        resolve_provider(
            database,
            store,
            {"x-ai-provider": "compatible", "x-ai-base-url": "https://gateway-one.example/v1"},
        ).api_key
        == "gateway-one-key"
    )


def test_keyring_failure_has_no_plaintext_fallback(tmp_path):
    class BrokenKeyring(TestKeyring):
        def set_password(self, *args):
            raise RuntimeError("credential failure with sensitive contents")

    store = CredentialStore(tmp_path, BrokenKeyring())
    with pytest.raises(DomainError, match="No plaintext fallback") as failure:
        store.save("deepseek", "", "secret")
    assert "sensitive contents" not in str(failure.value)
    assert list(tmp_path.iterdir()) == []


def test_lesson_addresses_validate_access_and_survive_refresh(harness, course):
    client, _, provider = harness
    first, second = concept_ids(course)
    course_path = f"/courses/{course['id']}"
    lesson_path = f"{course_path}/lessons/{first}"
    assert client.get(course_path).status_code == 200
    assert client.get(lesson_path).status_code == 200
    assert client.get(lesson_path).status_code == 200
    assert len(provider.calls) == 1  # HTML GETs never generate paid content.
    assert client.get(f"{course_path}/lessons/{second}").status_code == 403
    assert client.get(f"/courses/wrong-course/lessons/{first}").status_code == 404
    assert client.get("/courses/nonexistent").status_code == 404


def test_tutor_progression_is_saved_but_never_grants_mastery(harness, course):
    client, app, provider = harness
    first, second = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    provider.demonstrated = ["explain"]
    first_turn = client.post(
        f"/api/concepts/{first}/messages", json={"text": "My explanation", "client_id": "turn-one"}
    )
    assert first_turn.json()["next_action"] == "continue_discussion"
    provider.demonstrated = ["explain", "apply", "reason"]
    provider.remaining_gaps = []
    ready = client.post(
        f"/api/concepts/{first}/messages",
        json={"text": "A new application, with reasoning", "client_id": "turn-two"},
    )
    assert ready.status_code == 200
    assert ready.json()["next_action"] == "take_test"
    assert "test_recommendation" in ready.json()
    assert not ready.json()["text"].endswith("?")
    conversation = client.get(f"/api/concepts/{first}/conversation").json()
    assert conversation["context"]["chapter_id"] == course["plan"]["chapters"][0]["id"]
    assert conversation["context"]["unit_id"] == course["plan"]["chapters"][0]["units"][0]["id"]
    assert conversation["tutor_state"]["ready_for_test"]
    assert len(conversation["messages"]) == 4
    assert not client.get(f"/api/courses/{course['id']}").json()["progress"][second]["unlocked"]
    # A transport-level retry returns the saved reply without a second AI call.
    calls = len(provider.calls)
    assert (
        client.post(
            f"/api/concepts/{first}/messages",
            json={"text": "A new application, with reasoning", "client_id": "turn-two"},
        ).json()
        == ready.json()
    )
    assert len(provider.calls) == calls
    with TestClient(
        create_app(app.state.settings, lambda request: provider, NoResearch()),
        base_url="http://localhost",
    ) as restarted:
        restored = restarted.get(f"/api/concepts/{first}/conversation").json()
        assert restored == conversation
        # A failed objective test clears the advisory readiness, preserving the dialogue.
        attempt = issue(restarted, course["id"], first)
        restarted.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt, correct=0))
        restored = restarted.get(f"/api/concepts/{first}/conversation").json()
        assert not restored["tutor_state"].get("ready_for_test", False)
        assert len(restored["messages"]) == 4


def test_failed_tutor_call_keeps_user_message_and_retry_does_not_duplicate_it(harness, course):
    client, _, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    provider.fail = True
    payload = {"text": "A question I do not want to lose", "client_id": "retry-message"}
    assert client.post(f"/api/concepts/{first}/messages", json=payload).status_code == 502
    history = client.get(f"/api/concepts/{first}/conversation").json()["messages"]
    assert len(history) == 1 and history[0]["status"] == "failed"
    provider.fail = False
    assert client.post(f"/api/concepts/{first}/messages", json=payload).status_code == 200
    history = client.get(f"/api/concepts/{first}/conversation").json()["messages"]
    assert len(history) == 2 and history[0]["status"] == "answered"
    assert (
        client.post(
            f"/api/concepts/{first}/messages", json={**payload, "text": "different"}
        ).status_code
        == 409
    )


def test_ready_tutor_cannot_end_with_another_routine_question(harness, course, monkeypatch):
    client, _, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    original = provider._generate

    async def endless_question(system, prompt, output):
        result = await original(system, prompt, output)
        if output is TutorTurn:
            result.understanding.demonstrated = ["explain", "apply", "reason"]
            result.understanding.remaining_gaps = []
            result.text = "You understand it. Shall we do another unnecessary exercise?"
        return result

    monkeypatch.setattr(provider, "_generate", endless_question)
    response = client.post(
        f"/api/concepts/{first}/messages", json={"text": "My complete explanation and application"}
    )
    assert response.status_code == 502
    saved = client.get(f"/api/concepts/{first}/conversation").json()
    assert len(saved["messages"]) == 1 and saved["messages"][0]["status"] == "failed"


def test_saved_understanding_summary_is_sent_back_to_the_tutor(harness, course):
    client, app, provider = harness
    first, _ = concept_ids(course)
    client.post(f"/api/concepts/{first}/lesson")
    summary = (
        "Earlier discussion: the learner explained forces correctly but needs transfer practice."
    )
    with app.state.database.connect() as connection:
        connection.execute(
            "UPDATE concepts SET tutor_state = ? WHERE id = ?",
            (
                json.dumps(
                    {
                        "demonstrated": ["explain"],
                        "remaining_gaps": ["Transfer practice"],
                        "summary": summary,
                    }
                ),
                first,
            ),
        )
    assert (
        client.post(f"/api/concepts/{first}/messages", json={"text": "Let us continue"}).status_code
        == 200
    )
    _, prompt, _ = provider.calls[-1]
    assert prompt["previous_understanding"]["summary"] == summary
    assert prompt["context"]["unit"] == "Motion"
    assert prompt["objective"] == "Explain forces"
