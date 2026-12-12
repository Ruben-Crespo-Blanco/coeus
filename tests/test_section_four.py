import io
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app import create_app
from backend.assessment.evaluation import EvaluationBank
from backend.config import Settings
from backend.learning.visuals import Visual, VisualAudit, VisualPlan, calculate, formula, interval
from backend.schemas import AssessmentAudit, CoursePlan, QuestionBank, VariantAudit
from tests.conftest import TEXT, concept_ids, issue, make_pdf, submission
from tests.test_section_one import wait_job


@pytest.fixture
def extended(harness, monkeypatch):
    client, app, provider = harness
    original = provider._generate
    provider.reject_visual = False

    async def generate(system, prompt, output):
        data = json.loads(prompt)
        if output is CoursePlan:
            result = await original(system, prompt, output)
            if len(data.get("document_manifest", [])) > 1:
                result.chapters[0].units[0].concepts[1].source_pages = [
                    data["document_manifest"][-1]["first_page"]
                ]
            return result
        if output in {VisualPlan, VisualAudit, EvaluationBank, VariantAudit}:
            provider.calls.append((system, data, output))
            cited = {
                "text": "Illustration grounded in the supplied evidence.",
                "citations": [
                    {
                        "source_id": data["sources"][0]["source_id"],
                        "page": 1,
                        "quote": "Forces change the motion of objects.",
                    }
                ],
            }
            if output is VisualPlan:
                return VisualPlan(
                    visuals=[
                        Visual(
                            kind="simulation",
                            title="Proportional change",
                            purpose="Show a proportional relationship.",
                            reading_guide="Move x and read the resulting y.",
                            caption=cited,
                            alternative="A straight line showing an illustrative proportional relationship.",
                            expression="2*x",
                            minimum=0,
                            maximum=10,
                        )
                    ]
                )
            if output is VisualAudit:
                return VisualAudit(
                    supported=not provider.reject_visual,
                    numerically_correct=True,
                    appropriate_level=True,
                    rationale=cited,
                )
            if output is EvaluationBank:
                base = await original(
                    system,
                    json.dumps({"sources": data["sources"], "question_count": 2}),
                    QuestionBank,
                )
                prompts = [
                    "Use a tug-of-war system to explain resultant motion.",
                    "Which experiment distinguishes inertia from acceleration caused by a net force?",
                    "A ball rolls after the shove ends; distinguish explanations for its changing velocity.",
                    "Predict the response of a trolley with twice the inertia under a new push.",
                    "Plan a safety analysis for an elevator changing speed while carrying a passenger.",
                    "Evaluate a spacecraft steering proposal using thrusters in a vacuum.",
                ]
                banks = {}
                for index, phase in enumerate(("immediate", "delayed", "transfer")):
                    bank = base.model_dump()
                    for j, q in enumerate(bank["questions"]):
                        q["prompt"] = prompts[index * 2 + j]
                        if phase == "transfer":
                            q["skill"] = "transfer"
                    banks[phase] = bank
                return EvaluationBank.model_validate(banks)
            answer = await original(system, prompt, AssessmentAudit)
            return VariantAudit.model_validate(
                {
                    "answers": [
                        {
                            **a.model_dump(),
                            "objective_matches": True,
                            "skill_matches": True,
                            "difficulty_matches": True,
                        }
                        for a in answer.answers
                    ]
                }
            )
        return await original(system, prompt, output)

    monkeypatch.setattr(provider, "_generate", generate)
    return client, app, provider


def open_first(client, course):
    first = concept_ids(course)[0]
    assert client.post(f"/api/concepts/{first}/lesson").status_code == 200
    return first


def test_multi_pdf_manifest_duplicates_paths_and_original_page_provenance(extended):
    client, app, provider = extended
    a, b = make_pdf(), make_pdf(TEXT + " A second document provides further exercises.")
    duplicate = client.post(
        "/api/imports/preview", files=[("files", ("a.pdf", a)), ("files", ("copy.pdf", a))]
    ).json()
    assert not duplicate["valid"] and duplicate["files"][1]["duplicate_of"] == 0
    unsafe = client.post("/api/imports/preview", files={"files": ("../secret.pdf", a)}).json()
    assert not unsafe["valid"] and unsafe["files"][0]["error"]
    assert not provider.calls
    preview = client.post(
        "/api/imports/preview", files=[("files", ("same.pdf", a)), ("files", ("same.pdf", b))]
    ).json()
    assert preview["valid"] and preview["pages"] == 2
    job = client.post(
        f"/api/imports/{preview['import_id']}/start",
        json={"goal": "Learn across both documents", "retain_pdf": True},
    ).json()
    result = wait_job(client, job["id"])
    assert result["status"] == "succeeded", result
    course = client.get(f"/api/courses/{result['result']['course_id']}").json()
    assert len(course["plan"]["source_ids"]) == 2 and len(set(course["plan"]["source_ids"])) == 2
    first, second = concept_ids(course)
    for concept, expected in [
        (first, course["plan"]["source_ids"][0]),
        (second, course["plan"]["source_ids"][1]),
    ]:
        lesson = client.post(f"/api/concepts/{concept}/lesson").json()
        assert lesson["sections"][0]["citations"][0]["source_id"] == expected
        assert lesson["sections"][0]["citations"][0]["page"] == 1
        attempt = issue(client, course["id"], concept)
        client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt))
    repeated = client.post(
        f"/api/imports/{preview['import_id']}/start",
        json={"goal": "Learn across both documents", "retain_pdf": True},
    ).json()
    assert repeated["id"] == job["id"]
    with app.state.database.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM source_assets").fetchone()[0] == 2


def test_single_pdf_preflight_reuses_legacy_course_identity(extended, course):
    client, _, _ = extended
    preview = client.post(
        "/api/imports/preview", files={"files": ("renamed.pdf", make_pdf())}
    ).json()
    job = client.post(
        f"/api/imports/{preview['import_id']}/start", json={"goal": course["goal"]}
    ).json()
    assert wait_job(client, job["id"])["result"]["course_id"] == course["id"]


def test_notebook_search_export_and_test_boundary(extended, course):
    client, _, _ = extended
    first = open_first(client, course)
    client.post(f"/api/concepts/{first}/messages", json={"text": "Explain the idea of momentum"})
    payload = {"kind": "bookmark", "anchor_kind": "lesson", "anchor_id": "0"}
    bookmark = client.post(f"/api/concepts/{first}/notebook", json=payload).json()
    assert (
        client.post(f"/api/concepts/{first}/notebook", json=payload).json()["id"] == bookmark["id"]
    )
    note = client.post(
        f"/api/concepts/{first}/notebook", json={"body": "My own reusable explanation of momentum"}
    ).json()
    results = client.get("/api/search", params={"q": "momentum"}).json()
    assert {r["kind"] for r in results} >= {"personal note", "discussion"}
    assert any("#message-" in r["url"] for r in results)
    assert "Personal" in client.get("/api/notebook/export").text
    assert "original page 1" in client.get("/api/notebook/export").text
    second = concept_ids(course)[1]
    assert (
        client.post(f"/api/concepts/{second}/notebook", json={"body": "Bypass"}).status_code == 403
    )
    attempt = issue(client, course["id"], first)
    for path in (
        "/api/notebook",
        "/api/notebook/export",
        "/api/search?q=momentum",
        f"/api/concepts/{first}/visuals",
        f"/api/concepts/{first}/evaluations",
    ):
        assert client.get(path).status_code == 423
    assert client.put(f"/api/notebook/{note['id']}", json={"body": "change"}).status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")


def test_visuals_are_checked_persisted_and_math_is_not_executable(extended, course):
    client, _, provider = extended
    first = open_first(client, course)
    job = client.post(f"/api/jobs/visuals/{first}").json()
    assert wait_job(client, job["id"])["status"] == "succeeded"
    data = client.get(f"/api/concepts/{first}/visuals").json()
    assert data[0]["spec"]["kind"] == "simulation"
    assert data[0]["formula"]["op"] == "mul" and calculate("2*x", 3) == 6
    assert data[0]["spec"]["caption"]["citations"][0]["page"] == 1
    assert sum(call[2] is VisualAudit for call in provider.calls) == 1
    for code in ("__import__('os')", "x.__class__", "open('file')", "[x for x in range(10)]"):
        with pytest.raises(ValueError):
            formula(code)
    with pytest.raises(ValidationError):
        Visual(
            kind="simulation",
            title="Bad",
            caption=data[0]["spec"]["caption"],
            alternative="Bad division",
            expression="1/x",
            minimum=-1,
            maximum=1,
        )


def test_failed_visual_check_never_publishes_a_draft(extended, course):
    client, _, provider = extended
    first = open_first(client, course)
    provider.reject_visual = True
    job = client.post(f"/api/jobs/visuals/{first}").json()
    assert wait_job(client, job["id"])["status"] == "failed"
    assert client.get(f"/api/concepts/{first}/visuals").json() == []


def prepare_evaluation(client, first):
    job = client.post(f"/api/jobs/evaluations/{first}", json={"delay_days": 1}).json()
    result = wait_job(client, job["id"])
    assert result["status"] == "succeeded", result
    return result["result"]["evaluation_id"]


def test_evaluation_is_held_out_delayed_and_cannot_unlock_or_regrade(extended, course):
    client, app, _ = extended
    first = open_first(client, course)
    identifier = prepare_evaluation(client, first)
    metadata = client.get(f"/api/concepts/{first}/evaluations")
    assert "correct_option_ids" not in metadata.text and "questions" not in metadata.text
    assert client.post(f"/api/evaluations/{identifier}/delayed/start").status_code == 409
    with app.state.database.connect() as c:
        before = dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone())
    attempt = client.post(f"/api/evaluations/{identifier}/immediate/start").json()
    assert attempt["evaluation"]
    assert client.get("/api/notebook").status_code == 423
    result = client.post(f"/api/exams/{attempt['id']}/submit", json=submission(attempt)).json()
    assert result["evaluation"] and result["score"] == 1
    with app.state.database.connect() as c:
        assert dict(c.execute("SELECT * FROM concepts WHERE id=?", (first,)).fetchone()) == before
    assert client.post(f"/api/evaluations/{identifier}/immediate/start").status_code == 409
    assert client.post(f"/api/evaluations/{identifier}/delayed/start").status_code == 409
    with app.state.database.connect() as c:
        c.execute(
            "UPDATE attempts SET submitted_at=? WHERE id=?",
            ((datetime.now(timezone.utc) - timedelta(days=2)).isoformat(), attempt["id"]),
        )
    delayed = client.post(f"/api/evaluations/{identifier}/delayed/start").json()
    assert set(q["prompt"] for q in delayed["questions"]).isdisjoint(
        q["prompt"] for q in attempt["questions"]
    )
    client.post(f"/api/exams/{delayed['id']}/submit", json=submission(delayed, correct=0))
    transfer = client.post(f"/api/evaluations/{identifier}/transfer/start").json()
    assert all(q["skill"] == "transfer" for q in transfer["questions"])
    client.post(f"/api/exams/{transfer['id']}/leave")
    assert client.post(f"/api/evaluations/{identifier}/transfer/start").status_code == 409
    report = client.get("/api/evaluation/export")
    assert (
        course["id"] not in report.text
        and "Forces" not in report.text
        and "correct_option_ids" not in report.text
    )
    assert report.json()["observations"][0]["phases"]["transfer"] == {
        "score": None,
        "observed": False,
        "left": True,
    }


def test_time_measurement_is_opt_in_bounded_and_replay_safe(extended, course):
    client, app, _ = extended
    first = open_first(client, course)
    body = {"session_id": "time-session", "sequence": 1, "seconds": 30}
    assert client.post(f"/api/concepts/{first}/study-time", json=body).status_code == 409
    client.put("/api/study-time/settings", json={"enabled": True})
    assert client.post(f"/api/concepts/{first}/study-time", json=body).json()["recorded"] == 0
    with app.state.database.connect() as c:
        c.execute(
            "UPDATE study_sessions SET last_seen=?",
            ((datetime.now(timezone.utc) - timedelta(seconds=45)).isoformat(),),
        )
    assert (
        client.post(f"/api/concepts/{first}/study-time", json={**body, "sequence": 2}).json()[
            "recorded"
        ]
        == 30
    )
    assert (
        client.post(f"/api/concepts/{first}/study-time", json={**body, "sequence": 2}).json()[
            "recorded"
        ]
        == 0
    )
    client.put("/api/study-time/settings", json={"enabled": False})
    assert (
        client.post(f"/api/concepts/{first}/study-time", json={**body, "sequence": 3}).status_code
        == 409
    )


def test_section_four_archive_restores_artifacts_without_enabling_time_consent(extended, course):
    client, app, _ = extended
    first = open_first(client, course)
    client.post(f"/api/concepts/{first}/notebook", json={"body": "A private notebook entry"})
    job = client.post(f"/api/jobs/visuals/{first}").json()
    wait_job(client, job["id"])
    prepare_evaluation(client, first)
    client.put("/api/study-time/settings", json={"enabled": True})
    exported = client.get("/api/backups/export")
    assert exported.status_code == 200
    import zipfile

    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        data = json.loads(archive.read("learning.json"))
        assert data["notebook"] and data["visuals"] and data["evaluations"]
        assert not any(r["key"] == "study-time-consent" for r in data["app_state"])
    client.put("/api/study-time/settings", json={"enabled": False})
    preview = client.post("/api/backups/preview", files={"file": ("backup.zip", exported.content)})
    assert preview.status_code == 200, preview.text
    assert (
        client.post(
            "/api/backups/restore", json={"preview_id": preview.json()["preview_id"]}
        ).status_code
        == 200
    )
    assert not client.get("/api/study-time/settings").json()["enabled"]
    assert len(client.get(f"/api/concepts/{first}/visuals").json()) == 1


def test_launcher_readiness_without_starting_or_opening_a_browser(tmp_path):
    import sys

    result = subprocess.run(
        [sys.executable, "launcher.py", "--check", "--data-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[1],
        timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["ready"]


def test_production_profile_lock_prevents_a_second_server_before_job_recovery(tmp_path):
    from fastapi.testclient import TestClient

    settings = Settings(data_dir=tmp_path)
    with TestClient(create_app(settings), base_url="http://localhost") as first:
        assert first.get("/api/health").json()["profile"]
        with pytest.raises(RuntimeError, match="Another Coeus process"):
            with TestClient(create_app(settings), base_url="http://localhost"):
                pass


def test_hidden_formula_poles_and_unsupported_domains_are_rejected():

    with pytest.raises(ValueError):
        interval("1/(x-0.125)", 0, 1)
    with pytest.raises(ValueError):
        interval("x**x", 0, 1)
    assert interval("2*x+1", 0, 2) == (1, 5)


def test_original_page_snapshots_are_bounded_private_and_test_locked(extended, course):
    from PIL import Image

    client, _, _ = extended
    first = open_first(client, course)
    source_id = course["plan"]["source_id"]
    path = f"/api/sources/{source_id}/pages/1/image"
    assert client.get(path).status_code == 404
    assert (
        client.put(
            f"/api/sources/{source_id}/pdf", files={"file": ("source.pdf", make_pdf())}
        ).status_code
        == 200
    )
    snapshot = client.get(path)
    assert snapshot.status_code == 200, snapshot.text if snapshot.status_code != 200 else ""
    assert snapshot.headers["content-type"] == "image/png"
    assert snapshot.headers["cache-control"] == "no-store"
    with Image.open(io.BytesIO(snapshot.content)) as image:
        assert 0 < image.width <= 1600 and 0 < image.height <= 2200
    assert client.get(f"/api/sources/{source_id}/pages/999/image").status_code == 404
    assert client.get(f"/api/sources/{source_id}/pages/0/image").status_code == 400
    attempt = issue(client, course["id"], first)
    assert client.get(path).status_code == 423
    client.post(f"/api/exams/{attempt['id']}/leave")
    client.delete(f"/api/courses/{course['id']}")
    assert client.get(path).status_code == 404


def test_illustration_replacement_keeps_old_version_until_new_checks_pass(extended, course):
    client, _, provider = extended
    first = open_first(client, course)
    initial = client.post(f"/api/jobs/visuals/{first}").json()
    assert wait_job(client, initial["id"])["status"] == "succeeded"
    previous = client.get(f"/api/concepts/{first}/visuals").json()
    original = provider._generate

    async def changed_visual(system, prompt, output):
        value = await original(system, prompt, output)
        if output is VisualPlan:
            value.visuals[0].title += " replacement"
        return value

    provider._generate = changed_visual
    provider.reject_visual = True
    replacement = client.post(f"/api/jobs/visuals/{first}?replace=true").json()
    assert wait_job(client, replacement["id"])["status"] == "failed"
    assert client.get(f"/api/concepts/{first}/visuals").json() == previous
    provider.reject_visual = False
    resumed = client.post(f"/api/jobs/{replacement['id']}/resume").json()
    assert wait_job(client, resumed["id"])["status"] == "succeeded"
    saved = client.get(f"/api/concepts/{first}/visuals").json()
    assert saved[0]["id"] != previous[0]["id"]
    assert saved[0]["spec"]["reading_guide"]
