import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

import backend.generation.jobs as generation_jobs
from backend.app import create_app
from backend.config import Settings
from backend.errors import ContentValidationError, DomainError
from backend.generation.providers import HTTPProvider, ProviderConfig
from tests.conftest import FakeProvider, NoResearch, make_pdf
from tests.test_fresh_tests import open_first
from tests.test_section_one import wait_job


def enable(app, monkeypatch, delays=(0, 0, 0, 0, 0)):
    app.state.jobs.settings = replace(app.state.settings, automatic_generation_recovery=True)
    monkeypatch.setattr(generation_jobs, "RETRY_DELAYS", delays)


def queue(client, course, first):
    response = client.post(f"/api/jobs/exams/{course['id']}", json={"scope_id": first})
    assert response.status_code == 202, response.text
    return response.json()["id"]


def test_quality_failures_recover_without_learner_resuming_or_changing_model(
    harness, course, monkeypatch
):
    client, app, provider = harness
    first = open_first(client, course)
    enable(app, monkeypatch)
    original = provider._generate
    audits = []

    async def temporarily_rejected(system, prompt, output):
        value = await original(system, prompt, output)
        if output.__name__ == "FreshTestAudit":
            audits.append(json.loads(prompt))
            if len(audits) <= 3:
                value.answers[0].novel_scenario = False
        return value

    monkeypatch.setattr(provider, "_generate", temporarily_rejected)
    identifier = queue(client, course, first)
    ready = wait_job(client, identifier)
    assert ready["status"] == "succeeded", ready
    assert len(audits) == 4
    assert all(a["questions"][1:] == audits[0]["questions"][1:] for a in audits)
    assert sum(c[2].__name__ == "QuestionBank" for c in provider.calls) == 2  # Lesson + one draft.
    repairs = [c[1] for c in provider.calls if c[2].__name__ == "QuestionReplacements"]
    assert all(len(p["slots"]) == 1 for p in repairs)
    assert all(
        p["additional_requirements"]["rejected_checks"] == ["novel_scenario"] for p in repairs
    )
    assert all("correct_option_ids" not in json.dumps(p) for p in repairs)
    assert ready["error"] is None and ready["recovery"] == {}
    assert client.get("/api/active-exam").json() is None
    with app.state.database.connect() as connection:
        assert not connection.execute("SELECT 1 FROM concepts WHERE mastered=1").fetchone()


def test_waiting_recovery_deduplicates_and_can_be_cancelled(harness, course, monkeypatch):
    client, app, provider = harness
    first = open_first(client, course)
    enable(app, monkeypatch, (3600,) * 5)
    provider.bad_audit = True
    identifier = queue(client, course, first)
    waiting = wait_job(client, identifier, {"retrying"})
    assert waiting["error"] is None
    assert "novel_scenario" not in json.dumps(waiting)
    assert waiting["recovery"]["retry_at"]
    assert queue(client, course, first) == identifier
    calls = len(provider.calls)
    assert client.post(f"/api/jobs/{identifier}/cancel").json()["status"] == "cancelled"
    time.sleep(0.15)
    assert len(provider.calls) == calls
    assert client.get(f"/api/jobs/{identifier}").json()["status"] == "cancelled"


def test_usage_blocks_without_retrying_or_exposing_internal_checks(harness, course, monkeypatch):
    client, app, provider = harness
    first = open_first(client, course)
    enable(app, monkeypatch)
    original = provider._generate
    calls = 0

    async def no_allowance(system, prompt, output):
        nonlocal calls
        calls += 1
        raise DomainError("Private usage diagnostic", 409, recovery="usage")

    monkeypatch.setattr(provider, "_generate", no_allowance)
    identifier = queue(client, course, first)
    blocked = wait_job(client, identifier, {"blocked"})
    assert blocked["recovery"]["reason"] == "usage"
    assert blocked["recovery"]["retry_at"] is None
    assert "usage allowance" in blocked["error"]
    assert "Private" not in json.dumps(blocked)
    assert (
        "Private usage diagnostic"
        in client.get(f"/api/jobs/{identifier}/diagnostics").json()["last_error"]
    )
    time.sleep(0.15)
    assert calls == 1
    monkeypatch.setattr(provider, "_generate", original)
    assert client.post(f"/api/jobs/{identifier}/resume").status_code == 200
    assert wait_job(client, identifier)["status"] == "succeeded"


def test_transient_service_error_reconnects_automatically(harness, course, monkeypatch):
    client, app, provider = harness
    first = open_first(client, course)
    enable(app, monkeypatch)
    original = provider._generate
    calls = 0

    async def outage(system, prompt, output):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise DomainError("Temporary timeout; possibly billed", 504, recovery="provider")
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", outage)
    identifier = queue(client, course, first)
    assert wait_job(client, identifier)["status"] == "succeeded"
    assert calls == 3  # Failed author, successful author, successful audit.


def test_retry_budget_and_next_window_are_durable(harness):
    _, app, _ = harness
    settings = replace(app.state.settings, generation_retry_limit=2)
    current = datetime(2026, 12, 11, tzinfo=timezone.utc)
    error = ContentValidationError([{"type": "bank_disagreement"}])
    with app.state.database.connect() as connection:
        job = {"id": "budget"}
        first = generation_jobs.schedule_retry(connection, job, error, settings, current=current)
        assert datetime.fromisoformat(first["retry_at"]) > current
        second = generation_jobs.schedule_retry(
            connection, job, error, settings, current=current + timedelta(seconds=10)
        )
        assert second["attempts"] == 2
        assert datetime.fromisoformat(second["retry_at"]) == current + timedelta(days=1)
        resumed = generation_jobs.schedule_retry(
            connection, job, error, settings, current=current + timedelta(days=1)
        )
        assert resumed["attempts"] == 1


def test_provider_access_failures_are_distinguished_from_temporary_outages():
    provider = HTTPProvider(ProviderConfig("deepseek", "deepseek-flash", "test-key"))
    for status, expected in (
        (401, "connection"),
        (402, "balance"),
        (429, "provider"),
        (500, "provider"),
        (400, "connection"),
    ):
        error = provider._provider_error(
            httpx.Response(status, json={"error": {"message": "private provider body"}})
        )
        assert generation_jobs.recovery_category(error) == expected
        assert "private provider body" not in str(error)


def test_latest_failed_test_is_adopted_on_restart_without_replaying_old_requests(
    tmp_path, monkeypatch
):
    settings = Settings(
        data_dir=tmp_path, external_research=False, automatic_generation_recovery=False
    )
    provider = FakeProvider()
    app = create_app(settings, lambda _: provider, NoResearch(), exclusive=False)
    with TestClient(app, base_url="http://localhost") as client:
        course = client.post(
            "/api/courses",
            files={"file": ("source.pdf", make_pdf(), "application/pdf")},
            data={"goal": "Learn mechanics"},
        ).json()
        first = open_first(client, course)
        provider.bad_audit = True
        older = queue(client, course, first)
        assert wait_job(client, older)["status"] == "failed"
        latest = queue(client, course, first)
        # A new scored-test request gets its own fresh preparation.
        assert latest != older
        assert wait_job(client, latest)["status"] == "failed"
        # Simulate the old saved-draft format, which retained IDs without reasons.
        with app.state.database.connect() as connection:
            row = connection.execute(
                "SELECT key,data FROM app_state WHERE key LIKE ?", (f"fresh-bank:{latest}:%",)
            ).fetchone()
            saved = json.loads(row["data"])
            saved.pop("feedback", None)
            connection.execute(
                "UPDATE app_state SET data=? WHERE key=?", (json.dumps(saved), row["key"])
            )
    provider.bad_audit = False
    settings = replace(settings, automatic_generation_recovery=True)
    restarted = create_app(settings, lambda _: provider, NoResearch(), exclusive=False)
    with TestClient(restarted, base_url="http://localhost") as client:
        assert wait_job(client, latest)["status"] == "succeeded"
        assert client.get(f"/api/jobs/{older}").json()["status"] == "failed"
        repairs = [
            c[1]
            for c in provider.calls
            if c[2].__name__ == "QuestionReplacements"
            and c[1].get("additional_requirements", {}).get("fresh_test") == latest
        ]
        assert repairs[-1]["additional_requirements"]["rejected_checks"] == ["answer_key"]


def test_waiting_retry_schedule_survives_restart(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path, external_research=False)
    provider = FakeProvider()
    monkeypatch.setattr(generation_jobs, "RETRY_DELAYS", (3600,) * 5)
    app = create_app(settings, lambda _: provider, NoResearch(), exclusive=False)
    with TestClient(app, base_url="http://localhost") as client:
        course = client.post(
            "/api/courses",
            files={"file": ("source.pdf", make_pdf(), "application/pdf")},
            data={"goal": "Learn mechanics"},
        ).json()
        first = open_first(client, course)
        provider.bad_audit = True
        identifier = queue(client, course, first)
        waiting = wait_job(client, identifier, {"retrying"})
    provider.bad_audit = False
    restarted = create_app(settings, lambda _: provider, NoResearch(), exclusive=False)
    with TestClient(restarted, base_url="http://localhost") as client:
        recovered = client.get(f"/api/jobs/{identifier}").json()
        assert recovered["status"] == "retrying"
        assert recovered["recovery"] == waiting["recovery"]
        with restarted.state.database.connect() as connection:
            data = generation_jobs.read_recovery(connection, identifier)
            data["retry_at"] = "2000-01-01T00:00:00+00:00"
            connection.execute(
                "UPDATE app_state SET data=? WHERE key=?",
                (json.dumps(data), f"job-recovery:{identifier}"),
            )
        assert wait_job(client, identifier)["status"] == "succeeded"
