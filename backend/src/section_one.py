"""HTTP boundaries for session recovery, durable jobs, archives, and Trash."""

import asyncio
import base64
import json
from uuid import uuid4

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from backend.src import archives, curriculum, recovery
from backend.src.errors import DomainError
from backend.src.jobs import TERMINAL
from backend.src.models import StrictModel, TutorMessage
from backend.src.pedagogy import require_study_access


def router(database, manager, provider_factory, settings):
    api = APIRouter(prefix="/api")

    def config(request):
        provider = provider_factory(request)
        value = getattr(provider, "config", None)
        return {
            key: getattr(value, key)
            for key in ("provider", "model", "base_url")
            if value and hasattr(value, key)
        }

    @api.get("/session")
    def resume_position():
        return recovery.position(database)

    @api.post("/session/position")
    def save_position(payload: recovery.ReadingPosition):
        return recovery.position(database, payload)

    @api.get("/concepts/{concept_id}/draft")
    def chat_draft(concept_id: str):
        return recovery.chat_draft(database, concept_id)

    @api.get("/concepts/{concept_id}/position")
    def lesson_position(concept_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            curriculum.require_unlocked(connection, curriculum.get_concept(connection, concept_id))
            return recovery.read(connection, "position", concept_id)

    @api.post("/concepts/{concept_id}/draft")
    def save_chat_draft(concept_id: str, payload: recovery.ChatDraft):
        return recovery.chat_draft(database, concept_id, payload)

    @api.get("/exams/{attempt_id}/draft")
    def test_draft(attempt_id: str):
        return recovery.test_draft(database, attempt_id)

    @api.post("/exams/{attempt_id}/draft")
    def save_test_draft(attempt_id: str, payload: recovery.TestDraft):
        return recovery.test_draft(database, attempt_id, payload)

    @api.get("/concepts/{concept_id}/lesson")
    def cached_lesson(concept_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            concept = curriculum.get_concept(connection, concept_id)
            curriculum.require_unlocked(connection, concept)
            if not concept["lesson"]:
                return {"lesson": None, "needs_generation": True}
            lesson = curriculum.public_lesson(concept)
            if concept["remediation"]:
                lesson["remediation"] = json.loads(concept["remediation"])
            return {
                "lesson": lesson,
                "needs_generation": bool(
                    json.loads(concept["failed_questions"]) and not concept["remediation"]
                ),
            }

    @api.post("/jobs/courses", status_code=202)
    async def course_job(
        request: Request,
        file: UploadFile = File(...),
        goal: str = Form(...),
        retain_pdf: bool = Form(False),
        source_policy: str = Form("supplement"),
    ):
        if source_policy not in {"supplement", "uploaded_only"}:
            raise DomainError("Unknown source policy.")
        if (
            not goal.strip()
            or len(goal) > 2000
            or not (file.filename or "").lower().endswith(".pdf")
        ):
            raise DomainError("Select a PDF and provide a learning goal of 1–2000 characters.")
        data = await file.read(settings.max_upload_bytes + 1)
        await file.close()
        if len(data) > settings.max_upload_bytes:
            raise DomainError("PDF size limit is 20 MB.", 413)
        filename = (file.filename or "source.pdf").replace("\\", "/").split("/")[-1][:200]
        return manager.enqueue(
            "course",
            None,
            config(request),
            {
                "pdf": base64.b64encode(data).decode(),
                "filename": filename,
                "goal": goal.strip(),
                "retain_pdf": retain_pdf,
                "source_policy": source_policy,
            },
        )

    @api.post("/jobs/lessons/{concept_id}", status_code=202)
    def lesson_job(concept_id: str, request: Request):
        return manager.enqueue("lesson", concept_id, config(request), {})

    @api.post("/jobs/tutor/{concept_id}", status_code=202)
    def tutor_job(concept_id: str, payload: TutorMessage, request: Request):
        if not payload.text.strip():
            raise DomainError("Enter a message for the teacher.")
        return manager.enqueue(
            "tutor",
            concept_id,
            config(request),
            {
                "text": payload.text,
                "client_id": payload.client_id or uuid4().hex,
                "mode": payload.mode,
            },
        )

    @api.get("/jobs")
    def jobs():
        return manager.list()

    @api.get("/jobs/{identifier}")
    def job(identifier: str):
        return manager.get(identifier)

    @api.post("/jobs/{identifier}/cancel")
    async def cancel(identifier: str):
        return await manager.cancel(identifier)

    @api.post("/jobs/{identifier}/resume")
    def resume(identifier: str):
        return manager.resume(identifier)

    @api.get("/jobs/{identifier}/events")
    def events(identifier: str):
        manager.get(identifier)

        async def changes():
            previous = None
            while True:
                value = manager.get(identifier)
                encoded = json.dumps(value, ensure_ascii=False)
                if encoded != previous:
                    yield f"data: {encoded}\n\n"
                    previous = encoded
                else:
                    yield ": waiting\n\n"
                if value["status"] in TERMINAL:
                    return
                await asyncio.sleep(0.3)

        return StreamingResponse(
            changes(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    @api.get("/trash")
    def trash():
        with database.connect() as connection:
            require_study_access(connection)
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT id, title, deleted_at FROM courses WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC"
                )
            ]

    @api.post("/trash/{course_id}/restore", status_code=204)
    def restore_course(course_id: str):
        archives.restore_course(database, course_id)

    @api.delete("/trash/{course_id}", status_code=204)
    def purge_course(course_id: str):
        archives.purge_course(database, course_id)

    @api.get("/backups/export")
    def export():
        return Response(
            archives.export_archive(database),
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="coeus-learning-backup.coeus.zip"'
            },
        )

    @api.post("/backups/preview")
    async def preview(file: UploadFile = File(...)):
        raw = await file.read(archives.MAX_ARCHIVE_BYTES + 1)
        await file.close()
        if len(raw) > archives.MAX_ARCHIVE_BYTES:
            raise DomainError("Archive size limit is 100 MB.", 413)
        return archives.preview_restore(database, raw)

    @api.post("/backups/restore")
    def restore(payload: RestoreRequest):
        return archives.restore_archive(database, payload.preview_id)

    return api


class RestoreRequest(StrictModel):
    preview_id: str
