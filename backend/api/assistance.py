"""Voluntary hints on a saved tutor attempt, with durable request recovery."""

from fastapi import APIRouter, Request

from backend.api.http import provider_config
from backend.learning import assistance

router = APIRouter()


@router.get("/api/concepts/{concept_id}/messages/{message_id}/assistance")
def read(request: Request, concept_id: str, message_id: int):
    return assistance.read(request.app.state.database, concept_id, message_id)


@router.post("/api/concepts/{concept_id}/messages/{message_id}/assistance", status_code=202)
def hint(request: Request, concept_id: str, message_id: int, value: assistance.HintRequest):
    database = request.app.state.database
    row = assistance.request(database, concept_id, message_id, value)
    assistance.enqueue(database, request.app.state.jobs, provider_config(request), row)
    return assistance.read(database, concept_id, message_id)


@router.post(
    "/api/concepts/{concept_id}/messages/{message_id}/assistance/{identifier}/resume",
    status_code=202,
)
def resume(request: Request, concept_id: str, message_id: int, identifier: str):
    database = request.app.state.database
    row = assistance.resume(database, concept_id, message_id, identifier)
    assistance.enqueue(database, request.app.state.jobs, provider_config(request), row, resume=True)
    return assistance.read(database, concept_id, message_id)
