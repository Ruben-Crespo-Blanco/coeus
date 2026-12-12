"""Read and explicitly build non-authoritative conceptual connections."""

from fastapi import APIRouter, Query, Request

from backend.api.http import provider_config
from backend.learning import connections

router = APIRouter()


@router.get("/api/courses/{course_id}/connections")
def read(
    request: Request,
    course_id: str,
    across: bool = False,
    center: str | None = None,
    node_offset: int = Query(0, ge=0),
    edge_offset: int = Query(0, ge=0),
    hidden: bool = False,
):
    return connections.read(
        request.app.state.database,
        course_id,
        across=across,
        center=center,
        node_offset=node_offset,
        edge_offset=edge_offset,
        hidden=hidden,
    )


@router.post("/api/courses/{course_id}/connections", status_code=202)
def build(request: Request, course_id: str, value: connections.BuildConnections):
    return request.app.state.jobs.enqueue(
        "connections", course_id, provider_config(request), value.model_dump()
    )


@router.put("/api/connections/{identifier}/visibility")
def visibility(request: Request, identifier: str, value: connections.Visibility):
    return connections.set_visibility(request.app.state.database, identifier, value.hidden)
