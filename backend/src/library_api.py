"""Private reference tools, bounded imports, visuals and opt-in learning evaluation."""

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import Field

from backend.src import evaluation, imports, notebook, visuals
from backend.src.curriculum import now
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.models import StrictModel
from backend.src.pedagogy import require_study_access


class ImportStart(StrictModel):
    goal: str = Field(min_length=1, max_length=2000)
    retain_pdf: bool = False
    source_policy: str = "supplement"


def router(database, settings, manager, factory):
    api = APIRouter(prefix="/api")

    def config(request):
        value = getattr(factory(request), "config", None)
        return {
            key: getattr(value, key)
            for key in ("provider", "model", "base_url")
            if value and hasattr(value, key)
        }

    @api.post("/imports/preview")
    async def preview(files: list[UploadFile] = File(...)):
        received = []
        total = 0
        with database.connect() as c:
            require_study_access(c)
        if not 1 <= len(files) <= imports.MAX_FILES:
            raise DomainError("Select 1–20 PDFs.")
        with database.connect() as c:
            c.execute(
                "DELETE FROM imports WHERE created_at<?",
                ((datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),),
            )
        try:
            for file in files:
                data = await file.read(settings.max_upload_bytes + 1)
                total += len(data)
                if total > imports.MAX_BYTES:
                    raise DomainError("Combined PDF size exceeds 40 MB.", 413)
                received.append((file.filename or "", data))
            return imports.preview(database, settings, received)
        finally:
            for file in files:
                await file.close()

    @api.post("/imports/{identifier}/start", status_code=202)
    def start_import(identifier: str, value: ImportStart, request: Request):
        if not value.goal.strip() or value.source_policy not in {"supplement", "uploaded_only"}:
            raise DomainError("Provide a learning goal and valid source policy.")
        with database.connect() as c:
            require_study_access(c)
            row = c.execute("SELECT data FROM imports WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Import preview not found. Preview the selected PDFs again.", 404)
        job = manager.enqueue(
            "course",
            None,
            config(request),
            {
                "files": json.loads(row[0]),
                "goal": value.goal.strip(),
                "retain_pdf": value.retain_pdf,
                "source_policy": value.source_policy,
            },
        )
        return job

    @api.get("/search")
    def search(q: str = Query(..., min_length=1, max_length=200), course_id: str | None = None):
        return notebook.search(database, q, course_id)

    @api.get("/notebook")
    def notes(concept_id: str | None = None, course_id: str | None = None):
        return notebook.entries(database, concept_id, course_id)

    @api.get("/courses/{course_id}/notebook")
    def course_notes(course_id: str):
        return notebook.course_document(database, course_id)

    @api.put("/courses/{course_id}/notebook")
    def save_course_notes(course_id: str, value: notebook.CourseNoteEdit):
        return notebook.course_document(database, course_id, value)

    @api.post("/concepts/{concept_id}/notebook", status_code=201)
    def add_note(concept_id: str, value: notebook.Note):
        return notebook.create(database, concept_id, value)

    @api.put("/notebook/{identifier}")
    def edit_note(identifier: str, value: notebook.NoteEdit):
        notebook.change(database, identifier, value)
        return {"saved": True}

    @api.delete("/notebook/{identifier}", status_code=204)
    def delete_note(identifier: str):
        notebook.change(database, identifier)

    @api.get("/notebook/export")
    def export_notes(course_id: str | None = None):
        return Response(
            notebook.export(database, course_id),
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="personal-notebook.md"'},
        )

    @api.get("/concepts/{concept_id}/visuals")
    def saved_visuals(concept_id: str):
        return visuals.list_visuals(database, concept_id)

    @api.post("/jobs/visuals/{concept_id}", status_code=202)
    def visual_job(concept_id: str, request: Request):
        return manager.enqueue("visuals", concept_id, config(request), {})

    @api.get("/concepts/{concept_id}/evaluations")
    def saved_evaluations(concept_id: str):
        return evaluation.protocols(database, concept_id)

    @api.post("/jobs/evaluations/{concept_id}", status_code=202)
    def eval_job(concept_id: str, value: evaluation.EvaluationRequest, request: Request):
        return manager.enqueue("evaluation", concept_id, config(request), value.model_dump())

    @api.post("/evaluations/{identifier}/{phase}/start", status_code=201)
    def start_eval(identifier: str, phase: str):
        return evaluation.start(database, settings, identifier, phase)

    @api.get("/study-time/settings")
    def time_settings():
        with database.connect() as c:
            return {"enabled": evaluation.time_enabled(c)}

    @api.put("/study-time/settings")
    def time_optin(value: evaluation.TimePreference):
        with database.connect() as c:
            require_study_access(c)
            c.execute(
                "INSERT INTO app_state VALUES ('study-time-consent',?,?) ON CONFLICT(key) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",
                (value.model_dump_json(), now()),
            )
        return value.model_dump()

    @api.post("/concepts/{concept_id}/study-time")
    def time_heartbeat(concept_id: str, value: evaluation.Heartbeat):
        return evaluation.heartbeat(database, concept_id, value)

    @api.get("/evaluation/export")
    def export_evaluation():
        records = []
        with database.connect() as c:
            concepts = notebook.unlocked(c)
        for index, concept in enumerate(concepts):
            for protocol in evaluation.protocols(database, concept["id"]):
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
                            for p in evaluation.PHASES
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

    return api
