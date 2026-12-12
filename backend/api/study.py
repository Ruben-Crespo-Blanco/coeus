"""Lessons, tutor, notebook, learning gaps and source-reference endpoints."""

import base64
import json
from uuid import uuid4

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import Response

import backend.learning.diagnostics as diagnostics
import backend.learning.lessons as learning_lessons
import backend.learning.progress as learning_progress
import backend.learning.tutor as learning_tutor
import backend.learning.visuals as learning_visuals
import backend.learning.workspace as learning_workspace
import backend.materials as materials
import backend.policy as policy
from backend.api.http import generation_factory, provider_config
from backend.errors import DomainError
from backend.policy import require_study_access
from backend.runtime import utc_now
from backend.schemas import TutorMessage

router = APIRouter()


@router.get("/api/concepts/{concept_id}/diagnostic")
def diagnostic(request: Request, concept_id: str):
    return diagnostics.read(request.app.state.database, concept_id)


@router.post("/api/concepts/{concept_id}/diagnostic", status_code=202)
def start_diagnostic(request: Request, concept_id: str, value: diagnostics.StartDiagnostic):
    row = diagnostics.create(request.app.state.database, concept_id, value.client_id)
    diagnostics.enqueue(
        request.app.state.database, request.app.state.jobs, provider_config(request), row
    )
    return diagnostics.read(request.app.state.database, concept_id)


@router.post("/api/concepts/{concept_id}/diagnostics/{identifier}/answers", status_code=202)
def answer_diagnostic(
    request: Request, concept_id: str, identifier: str, value: diagnostics.DiagnosticAnswer
):
    row = diagnostics.answer(request.app.state.database, concept_id, identifier, value)
    diagnostics.enqueue(
        request.app.state.database, request.app.state.jobs, provider_config(request), row
    )
    return diagnostics.read(request.app.state.database, concept_id)


@router.post("/api/concepts/{concept_id}/diagnostics/{identifier}/{action}")
async def diagnostic_action(
    request: Request,
    concept_id: str,
    identifier: str,
    action: str,
    value: diagnostics.DiagnosticAction,
):
    row = diagnostics.act(
        request.app.state.database, concept_id, identifier, value.revision, action
    )
    if action == "stop" and row["job_id"]:
        job = request.app.state.jobs.get(row["job_id"])
        if job["status"] in {"queued", "running", "retrying"}:
            await request.app.state.jobs.cancel(row["job_id"])
    if action == "resume":
        with request.app.state.database.connect() as connection:
            prior = connection.execute(
                "SELECT config FROM jobs WHERE kind='diagnostic' AND json_extract(payload,'$.session_id')=? ORDER BY updated_at DESC LIMIT 1",
                (identifier,),
            ).fetchone()
        config = json.loads(prior[0]) if prior else provider_config(request)
        if prior:
            config.setdefault("role_routes", {})
        diagnostics.enqueue(request.app.state.database, request.app.state.jobs, config, row)
    return diagnostics.read(request.app.state.database, concept_id)


@router.get("/api/courses/{course_id}/next")
def next_activity(request: Request, course_id: str):
    database = request.app.state.database
    return learning_progress.next_activity(database, course_id)


@router.post("/api/concepts/{concept_id}/lesson")
async def lesson(concept_id: str, request: Request):
    database = request.app.state.database
    settings = request.app.state.settings
    return await learning_lessons.open_lesson(
        database,
        settings,
        generation_factory(request),
        request.app.state.research,
        concept_id,
    )


@router.get("/api/concepts/{concept_id}/messages")
def messages(request: Request, concept_id: str):
    database = request.app.state.database
    return learning_tutor.conversation(database, concept_id)["messages"]


@router.get("/api/concepts/{concept_id}/conversation")
def conversation(request: Request, concept_id: str):
    database = request.app.state.database
    return learning_tutor.conversation(database, concept_id)


@router.post("/api/concepts/{concept_id}/messages")
async def send_message(concept_id: str, message: TutorMessage, request: Request):
    database = request.app.state.database
    settings = request.app.state.settings
    if not message.text.strip():
        raise DomainError("Enter a message for the tutor.")
    return await learning_tutor.reply(
        database,
        generation_factory(request),
        concept_id,
        message.text,
        message.client_id,
        message.mode,
        message.web_search,
        message.search_query,
        request.app.state.tutor_research,
        settings.external_research,
    )


@router.get("/api/sources/{source_id}")
def source(request: Request, source_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        row = connection.execute(
            "SELECT sources.* FROM sources JOIN courses ON courses.id=sources.course_id WHERE sources.id=? AND courses.deleted_at IS NULL",
            (source_id,),
        ).fetchone()
        if not row:
            raise DomainError("Source not found.", 404)
        return {**dict(row), "pages": json.loads(row["pages"])}


@router.get("/api/session")
def resume_position(request: Request):
    database = request.app.state.database
    return learning_workspace.reading_position(database)


@router.post("/api/session/position")
def save_position(request: Request, payload: learning_workspace.ReadingPosition):
    database = request.app.state.database
    return learning_workspace.reading_position(database, payload)


@router.get("/api/concepts/{concept_id}/draft")
def chat_draft(request: Request, concept_id: str):
    database = request.app.state.database
    return learning_workspace.chat_draft(database, concept_id)


@router.get("/api/concepts/{concept_id}/position")
def lesson_position(request: Request, concept_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        policy.require_unlocked(connection, policy.get_concept(connection, concept_id))
        return learning_workspace.read_draft(connection, "position", concept_id)


@router.post("/api/concepts/{concept_id}/draft")
def save_chat_draft(request: Request, concept_id: str, payload: learning_workspace.ChatDraft):
    database = request.app.state.database
    return learning_workspace.chat_draft(database, concept_id, payload)


@router.get("/api/concepts/{concept_id}/lesson")
def cached_lesson(request: Request, concept_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        concept = policy.get_concept(connection, concept_id)
        policy.require_unlocked(connection, concept)
        if not concept["lesson"]:
            return {"lesson": None, "needs_generation": True}
        connection.execute("UPDATE concepts SET introduced=1 WHERE id=?", (concept_id,))
        lesson = learning_lessons.public_lesson(concept)
        if concept["remediation"]:
            lesson["remediation"] = json.loads(concept["remediation"])
        return {
            "lesson": lesson,
            "needs_generation": bool(
                json.loads(concept["failed_questions"]) and not concept["remediation"]
            ),
        }


@router.post("/api/jobs/lessons/{concept_id}", status_code=202)
def lesson_job(concept_id: str, request: Request):
    manager = request.app.state.jobs
    return manager.enqueue("lesson", concept_id, provider_config(request), {})


@router.post("/api/jobs/tutor/{concept_id}", status_code=202)
def tutor_job(concept_id: str, payload: TutorMessage, request: Request):
    manager = request.app.state.jobs
    if not payload.text.strip():
        raise DomainError("Enter a message for the teacher.")
    return manager.enqueue(
        "tutor",
        concept_id,
        provider_config(request),
        {
            "text": payload.text,
            "client_id": payload.client_id or uuid4().hex,
            "mode": payload.mode,
            "web_search": payload.web_search,
            "search_query": payload.search_query,
        },
    )


@router.get("/api/courses/{course_id}/dashboard")
def dashboard(request: Request, course_id: str):
    database = request.app.state.database
    settings = request.app.state.settings
    return learning_progress.dashboard(database, settings, course_id)


@router.get("/api/concepts/{concept_id}/gaps")
def gaps(request: Request, concept_id: str):
    database = request.app.state.database
    return learning_progress.list_gaps(database, concept_id)


@router.put("/api/gaps/{gap_id}")
def annotate(request: Request, gap_id: str, value: learning_progress.GapAnnotation):
    database = request.app.state.database
    return learning_progress.annotate(database, gap_id, value)


@router.get("/api/courses/{course_id}/review-queue")
def reviews(request: Request, course_id: str, limit: int = Query(3, ge=1, le=10)):
    database = request.app.state.database
    settings = request.app.state.settings
    return learning_progress.review_queue(database, settings, course_id, limit)


@router.put("/api/concepts/{concept_id}/review-deferral")
def defer(request: Request, concept_id: str, value: learning_progress.ReviewDeferral):
    database = request.app.state.database
    return learning_progress.defer_review(database, concept_id, value)


@router.put("/api/courses/{course_id}/review-deferrals")
def defer_remaining(request: Request, course_id: str, value: learning_progress.ReviewDeferral):
    database = request.app.state.database
    settings = request.app.state.settings
    queue = learning_progress.review_queue(database, settings, course_id, 10)
    if value.deferred:
        # Use the same due/error eligibility as the queue, not graded state.
        with database.connect() as connection:
            require_study_access(connection)
            connection.execute(
                "INSERT INTO review_deferrals SELECT id, 1, ? FROM concepts WHERE course_id=? AND (json_array_length(failed_questions)>0 OR (mastered=1 AND next_review_at<=?)) ON CONFLICT(concept_id) DO UPDATE SET deferred=1, updated_at=excluded.updated_at",
                (utc_now(), course_id, utc_now()),
            )
    else:
        with database.connect() as connection:
            require_study_access(connection)
            connection.execute(
                "UPDATE review_deferrals SET deferred=0, updated_at=? WHERE concept_id IN (SELECT id FROM concepts WHERE course_id=?)",
                (utc_now(), course_id),
            )
    return {"progress_unchanged": True, "deferred": value.deferred, "topics": queue["total"]}


@router.get("/api/sources/{source_id}/evidence")
def source_context(
    request: Request,
    source_id: str,
    page: int = Query(1, ge=1),
    quote: str = Query("", max_length=500),
):
    database = request.app.state.database
    return materials.context(database, source_id, page, quote)


@router.get("/api/sources/{source_id}/pdf")
def pdf(request: Request, source_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        materials.source(connection, source_id)
        asset = connection.execute(
            "SELECT pdf FROM source_assets WHERE source_id=?", (source_id,)
        ).fetchone()
        if not asset:
            raise DomainError(
                "The original PDF was not retained. Attach the matching source to enable page viewing.",
                404,
            )
    return Response(
        base64.b64decode(asset[0]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="source.pdf"',
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "no-store",
        },
    )


@router.get("/api/sources/{source_id}/pages/{page}/image")
def page_image(request: Request, source_id: str, page: int):
    database = request.app.state.database
    if page < 1:
        raise DomainError("Choose a positive page number.")
    return Response(
        materials.page_image(database, source_id, page),
        media_type="image/png",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.put("/api/sources/{source_id}/pdf")
async def attach(request: Request, source_id: str, file: UploadFile = File(...)):
    database = request.app.state.database
    settings = request.app.state.settings
    data = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if len(data) > settings.max_upload_bytes:
        raise DomainError("PDF size limit is 20 MB.", 413)
    return materials.attach_pdf(database, settings, source_id, data)


@router.get("/api/search")
def search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200),
    course_id: str | None = None,
):
    database = request.app.state.database
    return learning_workspace.search_notes(database, q, course_id)


@router.get("/api/notebook")
def notes(request: Request, concept_id: str | None = None, course_id: str | None = None):
    database = request.app.state.database
    return learning_workspace.list_notes(database, concept_id, course_id)


@router.get("/api/courses/{course_id}/notebook")
def course_notes(request: Request, course_id: str):
    database = request.app.state.database
    return learning_workspace.course_document(database, course_id)


@router.put("/api/courses/{course_id}/notebook")
def save_course_notes(request: Request, course_id: str, value: learning_workspace.CourseNoteEdit):
    database = request.app.state.database
    return learning_workspace.course_document(database, course_id, value)


@router.post("/api/concepts/{concept_id}/notebook", status_code=201)
def add_note(request: Request, concept_id: str, value: learning_workspace.Note):
    database = request.app.state.database
    return learning_workspace.create_note(database, concept_id, value)


@router.put("/api/notebook/{identifier}")
def edit_note(request: Request, identifier: str, value: learning_workspace.NoteEdit):
    database = request.app.state.database
    learning_workspace.edit_note(database, identifier, value)
    return {"saved": True}


@router.delete("/api/notebook/{identifier}", status_code=204)
def delete_note(request: Request, identifier: str):
    database = request.app.state.database
    learning_workspace.edit_note(database, identifier)


@router.get("/api/notebook/export")
def export_notes(request: Request, course_id: str | None = None):
    database = request.app.state.database
    return Response(
        learning_workspace.export_notes(database, course_id),
        media_type="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="personal-notebook.md"'},
    )


@router.get("/api/concepts/{concept_id}/visuals")
def saved_visuals(request: Request, concept_id: str):
    database = request.app.state.database
    return learning_visuals.list_visuals(database, concept_id)


@router.post("/api/jobs/visuals/{concept_id}", status_code=202)
def visual_job(concept_id: str, request: Request, replace: bool = False):
    database = request.app.state.database
    manager = request.app.state.jobs
    previous_ids = (
        [r["id"] for r in learning_visuals.list_visuals(database, concept_id)] if replace else []
    )
    return manager.enqueue(
        "visuals",
        concept_id,
        provider_config(request),
        {"replace": replace, "previous_ids": previous_ids},
    )
