"""Study dashboard and correction/assessment APIs with explicit test boundaries."""

import json

from fastapi import APIRouter, Request

from backend.src import assessment, corrections, curriculum, learning
from backend.src.errors import DomainError
from backend.src.memory import digest
from backend.src.pedagogy import require_study_access
from backend.src.quality_models import IssueReport


def router(database, manager, provider_factory, settings):
    api = APIRouter(prefix="/api")

    def config(request):
        value = getattr(provider_factory(request), "config", None)
        return {
            key: getattr(value, key)
            for key in ("provider", "model", "base_url")
            if value and hasattr(value, key)
        }

    @api.get("/courses/{course_id}/dashboard")
    def dashboard(course_id: str):
        return learning.dashboard(database, settings, course_id)

    @api.get("/concepts/{concept_id}/assessment")
    def assessment_status(concept_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            concept = curriculum.get_concept(connection, concept_id)
            curriculum.require_unlocked(connection, concept)
            rows = assessment.ensure_items(connection, concept)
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
                "warning": "Checked alternatives reduce repeated wording; they do not prove standardized difficulty or durable understanding.",
            }

    @api.post("/jobs/quality/{concept_id}", status_code=202)
    def prepare(concept_id: str, request: Request):
        with database.connect() as connection:
            require_study_access(connection)
            concept = curriculum.get_concept(connection, concept_id)
            curriculum.require_unlocked(connection, concept)
            rows = assessment.ensure_items(connection, concept)
            # Retired versions change the input identity; retrying unchanged work
            # remains deduplicated and reuses validated stages.
            retired = sorted(r["id"] for r in rows if r["status"] == "retired")
        return manager.enqueue("quality", concept_id, config(request), {"retired": digest(retired)})

    @api.post("/concepts/{concept_id}/reports", status_code=201)
    def report(concept_id: str, payload: IssueReport):
        return corrections.create_report(database, concept_id, payload)

    @api.get("/concepts/{concept_id}/reports")
    def reports(concept_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            concept = curriculum.get_concept(connection, concept_id)
            curriculum.require_unlocked(connection, concept)
            return [
                corrections.public_report(row)
                for row in connection.execute(
                    "SELECT * FROM content_reports WHERE concept_id=? ORDER BY created_at DESC",
                    (concept_id,),
                )
            ]

    @api.post("/jobs/reviews/{report_id}", status_code=202)
    def review(report_id: str, request: Request):
        return manager.enqueue("review", report_id, config(request), {})

    @api.get("/reports/{report_id}/revisions")
    def revisions(report_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            report = connection.execute(
                "SELECT * FROM content_reports WHERE id=?", (report_id,)
            ).fetchone()
            if not report:
                raise DomainError("Report not found.", 404)
            curriculum.require_unlocked(
                connection, curriculum.get_concept(connection, report["concept_id"])
            )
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

    return api
