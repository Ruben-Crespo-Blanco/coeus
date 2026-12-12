"""Test preparation, attempts, item quality and evaluation endpoints."""

import json

from fastapi import APIRouter, Request
from fastapi.responses import Response

import backend.assessment.attempts as assessment_attempts
import backend.assessment.evaluation as assessment_evaluation
import backend.assessment.items as assessment_items
import backend.assessment.preparation as assessment_preparation
import backend.assessment.reviews as assessment_reviews
import backend.learning.progress as learning_progress
import backend.learning.workspace as learning_workspace
import backend.policy as policy
from backend.api.http import provider_config
from backend.database import digest, encode
from backend.errors import DomainError
from backend.policy import require_study_access
from backend.runtime import utc_now
from backend.schemas import ExamRequest, ExamSubmission, IssueReport

router = APIRouter()


@router.get("/api/courses/{course_id}/history")
def history(request: Request, course_id: str):
    database = request.app.state.database
    learning_progress.course_detail(database, course_id)
    with database.connect() as connection:
        require_study_access(connection)
        return [
            {
                "id": row["id"],
                "scope": row["scope"],
                "purpose": row["purpose"],
                "result": json.loads(row["result"]),
                "context": assessment_attempts.attempt_context(connection, row),
            }
            for row in connection.execute(
                "SELECT * FROM attempts WHERE course_id = ? AND submitted_at IS NOT NULL ORDER BY submitted_at DESC",
                (course_id,),
            )
        ]


@router.post("/api/courses/{course_id}/exams", status_code=201)
async def exam(course_id: str, payload: ExamRequest, request: Request):
    database = request.app.state.database
    settings = request.app.state.settings

    return await assessment_preparation.start_test_synchronously(
        database,
        settings,
        lambda: request.app.state.provider_factory(request.headers),
        course_id,
        payload,
    )


@router.get("/api/courses/{course_id}/question-bank")
def question_bank(request: Request, course_id: str):
    database = request.app.state.database

    return assessment_preparation.practice_bank(database, course_id)


@router.post("/api/exams/{attempt_id}/submit")
def submit(request: Request, attempt_id: str, payload: ExamSubmission):
    database = request.app.state.database
    settings = request.app.state.settings
    return assessment_attempts.submit_exam(database, settings, attempt_id, payload)


@router.get("/api/active-exam")
def active_exam(request: Request):
    database = request.app.state.database
    return assessment_attempts.active_exam(database)


@router.post("/api/exams/{attempt_id}/leave", status_code=204)
def leave_exam(request: Request, attempt_id: str):
    database = request.app.state.database
    assessment_attempts.leave_exam(database, attempt_id)


@router.get("/api/exams/{attempt_id}/draft")
def test_draft(request: Request, attempt_id: str):
    database = request.app.state.database
    return learning_workspace.test_draft(database, attempt_id)


@router.post("/api/exams/{attempt_id}/draft")
def save_test_draft(request: Request, attempt_id: str, payload: learning_workspace.TestDraft):
    database = request.app.state.database
    return learning_workspace.test_draft(database, attempt_id, payload)


@router.post("/api/jobs/exams/{course_id}", status_code=202)
def exam_job(course_id: str, payload: ExamRequest, request: Request):
    manager = request.app.state.jobs
    if payload.purpose == "bank_practice":
        raise DomainError("Practice tests use the question bank without generation.")
    return assessment_preparation.request_test(
        manager, course_id, payload, provider_config(request)
    )


@router.get("/api/courses/{course_id}/assessments")
def assessment_inventory(request: Request, course_id: str):
    database = request.app.state.database

    return assessment_preparation.inventory(database, course_id)


@router.post("/api/courses/{course_id}/tests/start")
async def begin_test(course_id: str, payload: ExamRequest, request: Request):
    manager = request.app.state.jobs
    return await assessment_preparation.begin_test(
        manager, course_id, payload, lambda: provider_config(request)
    )


@router.post("/api/concepts/{concept_id}/preload", status_code=202)
def preload(concept_id: str, request: Request):
    manager = request.app.state.jobs

    return assessment_preparation.schedule_preload(manager, concept_id, provider_config(request))


@router.get("/api/concepts/{concept_id}/assessment")
def assessment_status(request: Request, concept_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        concept = policy.get_concept(connection, concept_id)
        policy.require_unlocked(connection, concept)
        rows = assessment_items.ensure_items(connection, concept)
        slots = {}
        for row in rows:
            slot = slots.setdefault(
                row["slot_id"],
                {
                    "slot_id": row["slot_id"],
                    "objective": row["objective"],
                    "skill": row["skill"],
                    "difficulty": row["difficulty"],
                    "eligible_versions": 0,
                    "retired_versions": 0,
                },
            )
            slot["eligible_versions"] += row["status"] == "eligible"
            slot["retired_versions"] += row["status"] == "retired"
        return {
            "slots": list(slots.values()),
            "available": all(s["eligible_versions"] for s in slots.values()),
            "warning": "Every scored attempt requires newly generated, independently checked scenarios. Comparable difficulty and durable understanding still need empirical validation.",
        }


@router.post("/api/jobs/quality/{concept_id}", status_code=202)
def prepare(concept_id: str, request: Request):
    database = request.app.state.database
    manager = request.app.state.jobs
    with database.connect() as connection:
        require_study_access(connection)
        concept = policy.get_concept(connection, concept_id)
        policy.require_unlocked(connection, concept)
        rows = assessment_items.ensure_items(connection, concept)
        # Retired versions change the input identity; retrying unchanged work
        # remains deduplicated and reuses validated stages.
        retired = sorted(r["id"] for r in rows if r["status"] == "retired")
    return manager.enqueue(
        "quality", concept_id, provider_config(request), {"retired": digest(retired)}
    )


@router.post("/api/concepts/{concept_id}/reports", status_code=201)
def report(request: Request, concept_id: str, payload: IssueReport):
    database = request.app.state.database
    return assessment_reviews.create_report(database, concept_id, payload)


@router.get("/api/concepts/{concept_id}/reports")
def reports(request: Request, concept_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        concept = policy.get_concept(connection, concept_id)
        policy.require_unlocked(connection, concept)
        return [
            assessment_reviews.public_report(row)
            for row in connection.execute(
                "SELECT * FROM content_reports WHERE concept_id=? ORDER BY created_at DESC",
                (concept_id,),
            )
        ]


@router.post("/api/jobs/reviews/{report_id}", status_code=202)
def review(report_id: str, request: Request):
    manager = request.app.state.jobs
    return manager.enqueue("review", report_id, provider_config(request), {})


@router.get("/api/reports/{report_id}/revisions")
def revisions(request: Request, report_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        report = connection.execute(
            "SELECT * FROM content_reports WHERE id=?", (report_id,)
        ).fetchone()
        if not report:
            raise DomainError("Report not found.", 404)
        policy.require_unlocked(connection, policy.get_concept(connection, report["concept_id"]))
        rows = connection.execute(
            "SELECT * FROM content_revisions WHERE report_id=? ORDER BY created_at",
            (report_id,),
        ).fetchall()
        # Question keys/rationales remain private; the issued attempt and its
        # submitted feedback record exactly which version was scored.
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                **(
                    {
                        "original": json.loads(row["original"]),
                        "replacement": json.loads(row["replacement"]),
                        "verification": json.loads(row["verification"]),
                    }
                    if report["target_kind"] != "question"
                    else {
                        "question_version": report["target_id"],
                        "status": report["status"],
                        "historical_scores_unchanged": True,
                    }
                ),
            }
            for row in rows
        ]


@router.get("/api/concepts/{concept_id}/evaluations")
def saved_evaluations(request: Request, concept_id: str):
    database = request.app.state.database
    return assessment_evaluation.protocols(database, concept_id)


@router.post("/api/jobs/evaluations/{concept_id}", status_code=202)
def eval_job(concept_id: str, value: assessment_evaluation.EvaluationRequest, request: Request):
    manager = request.app.state.jobs
    return manager.enqueue("evaluation", concept_id, provider_config(request), value.model_dump())


@router.post("/api/evaluations/{identifier}/{phase}/start", status_code=201)
def start_eval(request: Request, identifier: str, phase: str):
    database = request.app.state.database
    settings = request.app.state.settings
    return assessment_evaluation.start(database, settings, identifier, phase)


@router.get("/api/study-time/settings")
def time_settings(request: Request):
    database = request.app.state.database
    with database.connect() as c:
        return {"enabled": assessment_evaluation.time_enabled(c)}


@router.put("/api/study-time/settings")
def time_optin(request: Request, value: assessment_evaluation.TimePreference):
    database = request.app.state.database
    with database.connect() as c:
        require_study_access(c)
        c.execute(
            "INSERT INTO app_state VALUES ('study-time-consent',?,?) ON CONFLICT(key) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",
            (value.model_dump_json(), utc_now()),
        )
    return value.model_dump()


@router.post("/api/concepts/{concept_id}/study-time")
def time_heartbeat(request: Request, concept_id: str, value: assessment_evaluation.Heartbeat):
    database = request.app.state.database
    return assessment_evaluation.heartbeat(database, concept_id, value)


@router.get("/api/evaluation/export")
def export_evaluation(request: Request):
    database = request.app.state.database
    records = []
    with database.connect() as c:
        concepts = learning_workspace.unlocked(c)
    for index, concept in enumerate(concepts):
        for protocol in assessment_evaluation.protocols(database, concept["id"]):
            records.append(
                {
                    "topic": f"Topic {index + 1}",
                    "delay_days": protocol["delay_days"],
                    "phases": {
                        p: {
                            "score": protocol["phases"].get(p, {}).get("score"),
                            "observed": bool(protocol["phases"].get(p, {}).get("submitted_at")),
                            "left": protocol["phases"].get(p, {}).get("left", False),
                        }
                        for p in assessment_evaluation.PHASES
                    },
                    "active_seconds": protocol["active_seconds"],
                }
            )
    return Response(
        encode(
            {
                "observations": records,
                "limits": "Personal, single-use observations with unobserved values retained as null. Active-view time excludes detected idle/hidden periods, is not total study time, and has heartbeat granularity. No comparison group or causal improvement claim.",
            }
        ),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="learning-observations.json"'},
    )
