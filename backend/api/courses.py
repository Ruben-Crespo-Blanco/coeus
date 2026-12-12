"""Course import, library listing and course-navigation endpoints."""

import base64
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse

import backend.learning.courses as learning_courses
import backend.learning.progress as learning_progress
import backend.policy as policy
from backend.api.http import STATIC, provider_config
from backend.errors import DomainError
from backend.policy import require_study_access
from backend.schemas import ImportStart

router = APIRouter()


@router.get("/", include_in_schema=False)
def index(request: Request):
    return FileResponse(STATIC / "index.html")


@router.get("/courses/{course_id}", include_in_schema=False)
def course_page(request: Request, course_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        if not connection.execute(
            "SELECT 1 FROM courses WHERE id = ? AND deleted_at IS NULL", (course_id,)
        ).fetchone():
            raise DomainError("Course not found.", 404)
    return FileResponse(STATIC / "index.html")


@router.get("/courses/{course_id}/lessons/{concept_id}", include_in_schema=False)
def lesson_page(request: Request, course_id: str, concept_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        concept = policy.get_concept(connection, concept_id)
        if concept["course_id"] != course_id:
            raise DomainError("Lesson not found in this course.", 404)
        policy.require_unlocked(connection, concept)
    return FileResponse(STATIC / "index.html")


@router.get("/api/courses")
def list_courses(request: Request):
    database = request.app.state.database
    with database.connect() as connection:
        return [
            dict(row)
            for row in connection.execute(
                "SELECT id, title, goal, created_at FROM courses WHERE deleted_at IS NULL ORDER BY created_at DESC"
            )
        ]


@router.post("/api/courses", status_code=201)
async def upload_course(
    request: Request,
    file: UploadFile = File(...),
    goal: str = Form("Learn this material thoroughly"),
    retain_pdf: bool = Form(False),
    source_policy: str = Form("supplement"),
):
    database = request.app.state.database
    settings = request.app.state.settings
    if len(goal) > 2000 or not goal.strip():
        raise DomainError("Provide a learning goal of 1–2000 characters.")
    if not (file.filename or "").lower().endswith(".pdf"):
        raise DomainError("Only PDF uploads are supported.")
    try:
        data = await file.read(settings.max_upload_bytes + 1)
    finally:
        await file.close()
    if len(data) > settings.max_upload_bytes:
        raise DomainError("PDF size limit is 20 MB.", 413)
    filename = (file.filename or "source.pdf").replace("\\", "/").split("/")[-1][:200]
    course_id = await learning_courses.create_course(
        database,
        settings,
        lambda: request.app.state.provider_factory(request.headers),
        data,
        filename,
        goal.strip(),
        retain_pdf,
        source_policy,
    )
    return learning_progress.course_detail(database, course_id)


@router.get("/api/courses/{course_id}")
def course(request: Request, course_id: str):
    database = request.app.state.database
    return learning_progress.course_detail(database, course_id)


@router.post("/api/jobs/courses", status_code=202)
async def course_job(
    request: Request,
    file: UploadFile = File(...),
    goal: str = Form(...),
    retain_pdf: bool = Form(False),
    source_policy: str = Form("supplement"),
):
    settings = request.app.state.settings
    manager = request.app.state.jobs
    if source_policy not in {"supplement", "uploaded_only"}:
        raise DomainError("Unknown source policy.")
    if not goal.strip() or len(goal) > 2000 or not (file.filename or "").lower().endswith(".pdf"):
        raise DomainError("Select a PDF and provide a learning goal of 1–2000 characters.")
    data = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if len(data) > settings.max_upload_bytes:
        raise DomainError("PDF size limit is 20 MB.", 413)
    filename = (file.filename or "source.pdf").replace("\\", "/").split("/")[-1][:200]
    return manager.enqueue(
        "course",
        None,
        provider_config(request),
        {
            "pdf": base64.b64encode(data).decode(),
            "filename": filename,
            "goal": goal.strip(),
            "retain_pdf": retain_pdf,
            "source_policy": source_policy,
        },
    )


@router.post("/api/imports/preview")
async def preview(request: Request, files: list[UploadFile] = File(...)):
    database = request.app.state.database
    settings = request.app.state.settings
    received = []
    total = 0
    with database.connect() as c:
        require_study_access(c)
    if not 1 <= len(files) <= learning_courses.MAX_FILES:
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
            if total > learning_courses.MAX_BYTES:
                raise DomainError("Combined PDF size exceeds 40 MB.", 413)
            received.append((file.filename or "", data))
        return learning_courses.preview_import(database, settings, received)
    finally:
        for file in files:
            await file.close()


@router.post("/api/imports/{identifier}/start", status_code=202)
def start_import(identifier: str, value: ImportStart, request: Request):
    database = request.app.state.database
    manager = request.app.state.jobs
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
        provider_config(request),
        {
            "files": json.loads(row[0]),
            "goal": value.goal.strip(),
            "retain_pdf": value.retain_pdf,
            "source_policy": value.source_policy,
        },
    )
    return job
