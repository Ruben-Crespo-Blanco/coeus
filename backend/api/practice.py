"""Open practice never calls scored assessment submission or progress recording."""

from fastapi import APIRouter, Query, Request
from pydantic import Field

from backend.api.http import provider_config
from backend.errors import DomainError
from backend.learning import assistance, practice, practice_help
from backend.schemas import StrictModel

router = APIRouter()


class Action(StrictModel):
    revision: int = Field(ge=0)


@router.get("/api/concepts/{concept_id}/practice")
def inventory(request: Request, concept_id: str, offset: int = Query(0, ge=0)):
    return practice.inventory(request.app.state.database, concept_id, offset)


@router.post("/api/concepts/{concept_id}/practice", status_code=202)
def create(request: Request, concept_id: str, value: practice.NewSession):
    database = request.app.state.database
    row = practice.create(database, concept_id, value)
    if row["state"] == "preparing":
        practice.enqueue(
            database, request.app.state.jobs, provider_config(request), "practice_problem", row
        )
    return practice.read(database, row["id"])


@router.get("/api/practice/{identifier}")
def read(request: Request, identifier: str):
    return practice.read(request.app.state.database, identifier)


@router.put("/api/practice/{identifier}/draft")
def draft(request: Request, identifier: str, value: practice.Draft):
    return practice.save_draft(request.app.state.database, identifier, value)


@router.post("/api/practice/{identifier}/submissions", status_code=202)
def submit(request: Request, identifier: str, value: practice.Submit):
    database = request.app.state.database
    row = practice.submit(database, identifier, value)
    practice.enqueue(
        database, request.app.state.jobs, provider_config(request), "practice_feedback", row
    )
    return practice.read(database, identifier)


@router.post("/api/practice/{identifier}/submissions/{submission_id}/resume", status_code=202)
def resume_feedback(request: Request, identifier: str, submission_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        practice.owned(connection, identifier)
        row = connection.execute(
            "SELECT * FROM practice_submissions WHERE id=? AND session_id=?",
            (submission_id, identifier),
        ).fetchone()
        if not row:
            raise DomainError("Practice submission not found in this session.", 404)
        row = dict(row)
    practice.enqueue(
        database,
        request.app.state.jobs,
        provider_config(request),
        "practice_feedback",
        row,
        resume=True,
    )
    return practice.read(database, identifier)


@router.post("/api/practice/{identifier}/submissions/{submission_id}/help", status_code=202)
def hint(request: Request, identifier: str, submission_id: str, value: assistance.HintRequest):
    database = request.app.state.database
    row = practice_help.request(database, identifier, submission_id, value)
    practice_help.enqueue(
        database, request.app.state.jobs, provider_config(request), identifier, row
    )
    return practice.read(database, identifier)


@router.post(
    "/api/practice/{identifier}/submissions/{submission_id}/help/{event_id}/resume", status_code=202
)
def resume_hint(request: Request, identifier: str, submission_id: str, event_id: str):
    database = request.app.state.database
    with database.connect() as connection:
        practice_help.owned(connection, identifier, submission_id)
        row = connection.execute(
            "SELECT * FROM practice_help WHERE id=? AND submission_id=?", (event_id, submission_id)
        ).fetchone()
        if not row:
            raise DomainError("Practice help not found in this submission.", 404)
        row = dict(row)
    practice_help.enqueue(
        database, request.app.state.jobs, provider_config(request), identifier, row, resume=True
    )
    return practice.read(database, identifier)


@router.post("/api/practice/{identifier}/{action}")
async def change(request: Request, identifier: str, action: str, value: Action):
    database = request.app.state.database
    if action == "prepare":
        with database.connect() as connection:
            concept, row = practice.owned(connection, identifier)
            practice.require_current(connection, concept, row, states=("preparing",))
            row = dict(row)
        practice.enqueue(
            database,
            request.app.state.jobs,
            provider_config(request),
            "practice_problem",
            row,
            resume=True,
        )
        return practice.read(database, identifier)
    result = practice.change_state(database, identifier, value.revision, action)
    if action in {"stop", "conclude"}:
        ids = [
            result["job_id"],
            *[s["job_id"] for s in result["submissions"]],
            *[h["job_id"] for s in result["submissions"] for h in s["help"]],
        ]
        for job_id in filter(None, ids):
            job = request.app.state.jobs.get(job_id)
            if job["status"] in {"queued", "running", "retrying"}:
                await request.app.state.jobs.cancel(job_id)
    if action == "resume" and result["state"] == "preparing":
        practice.enqueue(
            database,
            request.app.state.jobs,
            provider_config(request),
            "practice_problem",
            result,
            resume=True,
        )
    return practice.read(database, identifier)
