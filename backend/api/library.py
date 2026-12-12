"""Durable task controls, study recovery, Trash and archive endpoints."""

import asyncio
import json

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

import backend.archives as archives
import backend.learning.progress as learning_progress
from backend.api.http import provider_config
from backend.errors import DomainError
from backend.generation.jobs import TERMINAL
from backend.policy import require_study_access
from backend.runtime import profile_id
from backend.schemas import RestoreRequest

router = APIRouter()


@router.get("/api/health")
def health(request: Request):
    settings = request.app.state.settings
    return {
        "status": "ok",
        "mode": "local-single-learner",
        "application": "coeus",
        "profile": profile_id(settings.data_dir),
    }


@router.get("/api/memory")
def memory(request: Request):
    database = request.app.state.database
    with database.connect() as connection:
        result = {
            "courses": connection.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
            "lessons": connection.execute(
                "SELECT COUNT(*) FROM concepts WHERE lesson IS NOT NULL"
            ).fetchone()[0],
            "concepts": connection.execute("SELECT COUNT(*) FROM concepts").fetchone()[0],
            "chapters": 0,
            "units": 0,
            "questions": 0,
        }
        for row in connection.execute("SELECT plan FROM courses"):
            chapters = json.loads(row["plan"])["chapters"]
            result["chapters"] += len(chapters)
            result["units"] += sum(len(chapter["units"]) for chapter in chapters)
        for row in connection.execute("SELECT lesson FROM concepts WHERE lesson IS NOT NULL"):
            result["questions"] += len(json.loads(row["lesson"])["questions"])
        result["generations"] = [
            dict(row)
            for row in connection.execute(
                "SELECT status, COUNT(*) AS count FROM generations GROUP BY status"
            )
        ]
        return result


@router.get("/api/courses/{course_id}/generations")
def generations(request: Request, course_id: str):
    database = request.app.state.database
    learning_progress.course_detail(database, course_id)
    with database.connect() as connection:
        rows = connection.execute(
            """SELECT id, stage, provider, model, status, created_at, updated_at, diagnostics
            FROM generations WHERE owner_id = ? OR owner_id IN (SELECT id FROM concepts WHERE course_id = ?)
            ORDER BY created_at DESC""",
            (course_id, course_id),
        ).fetchall()
        return [
            {
                **dict(row),
                "diagnostics": json.loads(row["diagnostics"]),
                "attempts": [
                    {
                        "attempt": item["attempt"],
                        "status": item["status"],
                        "diagnostics": json.loads(item["diagnostics"]),
                    }
                    for item in connection.execute(
                        "SELECT attempt, status, diagnostics FROM generation_responses WHERE generation_id = ? ORDER BY id",
                        (row["id"],),
                    )
                ],
            }
            for row in rows
        ]


@router.get("/api/generations/{generation_id}")
def generation(request: Request, generation_id: str):
    # Metadata only: drafts can contain test answer keys and remain private in SQLite.
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        row = connection.execute(
            "SELECT id, stage, provider, model, status, created_at, updated_at, diagnostics FROM generations WHERE id = ?",
            (generation_id,),
        ).fetchone()
        if not row:
            raise DomainError("Generation not found.", 404)
        attempts = connection.execute(
            "SELECT attempt, status, diagnostics FROM generation_responses WHERE generation_id = ? ORDER BY id",
            (generation_id,),
        ).fetchall()
        return {
            **dict(row),
            "diagnostics": json.loads(row["diagnostics"]),
            "attempts": [
                {**dict(attempt), "diagnostics": json.loads(attempt["diagnostics"])}
                for attempt in attempts
            ],
        }


@router.delete("/api/courses/{course_id}", status_code=204)
def delete_course(request: Request, course_id: str):
    database = request.app.state.database
    archives.trash_course(database, course_id)


@router.get("/api/jobs")
def jobs(request: Request):
    manager = request.app.state.jobs
    return manager.list()


@router.get("/api/jobs/{identifier}")
def job(request: Request, identifier: str):
    manager = request.app.state.jobs
    return manager.get(identifier)


@router.get("/api/jobs/{identifier}/diagnostics")
def job_diagnostics(request: Request, identifier: str):
    manager = request.app.state.jobs
    return manager.diagnostics(identifier)


@router.post("/api/jobs/{identifier}/cancel")
async def cancel(request: Request, identifier: str):
    manager = request.app.state.jobs
    return await manager.cancel(identifier)


@router.post("/api/jobs/{identifier}/resume")
def resume(identifier: str, request: Request, use_current: bool = False):
    manager = request.app.state.jobs
    return manager.resume(
        identifier, provider_config(request) if use_current else None, use_current=use_current
    )


@router.get("/api/jobs/{identifier}/events")
def events(request: Request, identifier: str):
    manager = request.app.state.jobs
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


@router.get("/api/trash")
def trash(request: Request):
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
        return [
            dict(row)
            for row in connection.execute(
                "SELECT id, title, deleted_at FROM courses WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC"
            )
        ]


@router.post("/api/trash/{course_id}/restore", status_code=204)
def restore_course(request: Request, course_id: str):
    database = request.app.state.database
    archives.restore_course(database, course_id)


@router.delete("/api/trash/{course_id}", status_code=204)
def purge_course(request: Request, course_id: str):
    database = request.app.state.database
    archives.purge_course(database, course_id)


@router.get("/api/backups/export")
def export(request: Request):
    database = request.app.state.database
    return Response(
        archives.export_archive(database),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="coeus-learning-backup.coeus.zip"'},
    )


@router.post("/api/backups/preview")
async def preview(request: Request, file: UploadFile = File(...)):
    database = request.app.state.database
    raw = await file.read(archives.MAX_ARCHIVE_BYTES + 1)
    await file.close()
    if len(raw) > archives.MAX_ARCHIVE_BYTES:
        raise DomainError("Archive size limit is 100 MB.", 413)
    return archives.preview_restore(database, raw)


@router.post("/api/backups/restore")
def restore(request: Request, payload: RestoreRequest):
    database = request.app.state.database
    return archives.restore_archive(database, payload.preview_id)
