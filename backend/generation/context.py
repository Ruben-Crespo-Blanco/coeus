"""Inspect assembled request metadata, never prompts, hidden solutions or reasoning."""

import json
import math
from uuid import uuid4

from pydantic import Field

from backend.database import encode
from backend.errors import DomainError
from backend.generation.routing import STAGE_ROLES
from backend.generation.usage import output_budget
from backend.policy import get_concept, require_study_access, require_unlocked
from backend.runtime import generation_job, utc_now
from backend.schemas import StrictModel


class SourceSpan(StrictModel):
    source_id: str
    pages: list[int]


class HistoryDetails(StrictModel):
    message_ids: list[int] = Field(default_factory=list, max_length=100)
    current_message_id: int | None = None
    summary_version: str = Field(default="none", max_length=100)
    omitted_older_messages: int = Field(default=0, ge=0)


class RequestManifest(StrictModel):
    schema_version: int = 1
    owner_id: str
    stage: str
    role: str
    provider: str
    model: str
    endpoint: str
    role_revision: int = 0
    route_revision: int = 0
    inherited: bool = True
    private: bool
    cached: bool
    source_spans: list[SourceSpan]
    lesson_section_indexes: list[int]
    history: HistoryDetails
    estimated_input_tokens: int
    estimated_output_reserve: int
    estimation: str
    includes_complete_new_question: bool = True


def build_manifest(engine, system, prompt, output, *, cached, history=None):
    try:
        assembled = json.loads(prompt)
    except (ValueError, TypeError):
        assembled = {}
    if not isinstance(assembled, dict):
        assembled = {}
    spans = {}
    # Read only actual source bundles, not text inside learner messages or solutions.
    for source in assembled.get("sources", []):
        if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
            continue
        supplied = source.get("pages", {})
        if isinstance(supplied, dict):
            pages = {int(page) for page in supplied if str(page).isdigit() and int(page) > 0}
        else:
            pages = {
                page["page"]
                for page in supplied
                if isinstance(page, dict) and type(page.get("page")) is int and page["page"] > 0
            }
        spans.setdefault(source["source_id"], set()).update(pages)
    from backend.generation.engine import structured_system

    actual_system = structured_system(system, output)
    route = engine.route
    lesson = assembled.get("lesson", [])
    reserve = output_budget.get() or (16000 if engine.provider_name == "deepseek" else 12000)
    return RequestManifest(
        owner_id=engine.owner_id,
        stage=output.__name__,
        role=route.get("role", STAGE_ROLES.get(output.__name__, "custom")),
        provider=engine.provider_name,
        model=engine.model,
        endpoint=engine.endpoint,
        role_revision=route.get("role_revision", 0),
        route_revision=route.get("route_revision", 0),
        inherited=route.get("inherited", True),
        private=output.__name__ != "TutorTurn",
        cached=cached,
        source_spans=[
            SourceSpan(source_id=identifier, pages=sorted(pages))
            for identifier, pages in sorted(spans.items())
        ],
        lesson_section_indexes=list(range(len(lesson))) if isinstance(lesson, list) else [],
        history=HistoryDetails.model_validate(history or {}),
        estimated_input_tokens=math.ceil(
            (len(actual_system.encode("utf-8")) + len(prompt.encode("utf-8"))) / 4
        ),
        estimated_output_reserve=reserve,
        estimation="Estimates: initial assembled UTF-8 bytes / 4, including JSON schema. Output reserve is an estimate, not a model context limit. Provider framing and repair turns add tokens. No new question or source span was truncated.",
    )


def record_manifest(engine, system, prompt, output, generation_id, *, cached, history=None):
    value = build_manifest(engine, system, prompt, output, cached=cached, history=history)
    with engine.database.connect() as connection:
        connection.execute(
            "INSERT INTO request_manifests VALUES (?,?,?,?,?)",
            (
                uuid4().hex,
                generation_id,
                generation_job.get(),
                encode(value.model_dump()),
                utc_now(),
            ),
        )


def public_manifest(connection, row):
    value = RequestManifest.model_validate_json(row["data"]).model_dump()
    value["private"] = value["stage"] != "TutorTurn"
    accessible = False
    try:
        concept = get_concept(connection, value["owner_id"])
        require_unlocked(connection, concept)
        accessible = True
    except DomainError:
        pass
    if value["private"] or not accessible:
        value["source_count"] = len(value.pop("source_spans"))
        value.pop("lesson_section_indexes")
        value.pop("history")
        value["scope"] = (
            "Private generation: metadata only; no source passages, prompts, keys, private teaching or model reasoning."
        )
    else:
        # Metadata remains useful after a source is removed, without exposing its old ID/pages.
        value["source_spans"] = [
            span
            for span in value["source_spans"]
            if connection.execute(
                "SELECT 1 FROM sources s JOIN courses c ON c.id=s.course_id WHERE s.id=? AND c.id=? AND c.deleted_at IS NULL",
                (span["source_id"], concept["course_id"]),
            ).fetchone()
        ]
        value["scope"] = (
            "Accessible teacher request metadata. Source evidence opens through ordinary study access. Model reasoning and raw prompts are never included."
        )
    return {
        "id": row["id"],
        "generation_id": row["generation_id"],
        "created_at": row["created_at"],
        **value,
    }


def for_job(database, identifier):
    with database.connect() as connection:
        require_study_access(connection)
        job = connection.execute("SELECT owner_id FROM jobs WHERE id=?", (identifier,)).fetchone()
        if not job:
            raise DomainError("Generation task not found.", 404)
        return [
            public_manifest(connection, row)
            for row in connection.execute(
                "SELECT * FROM request_manifests WHERE job_id=? ORDER BY created_at,id",
                (identifier,),
            )
        ]


def for_concept(database, concept_id):
    with database.connect() as connection:
        require_study_access(connection)
        require_unlocked(connection, get_concept(connection, concept_id))
        return [
            public_manifest(connection, row)
            for row in connection.execute(
                "SELECT m.* FROM request_manifests m JOIN generations g ON g.id=m.generation_id WHERE g.owner_id=? AND g.stage='TutorTurn' ORDER BY m.created_at DESC LIMIT 20",
                (concept_id,),
            )
        ]


def validate_library(connection):
    for row in connection.execute(
        "SELECT m.data,g.owner_id,g.stage FROM request_manifests m JOIN generations g ON g.id=m.generation_id"
    ):
        value = RequestManifest.model_validate_json(row["data"])
        if (
            value.owner_id != row["owner_id"]
            or value.stage != row["stage"]
            or value.private != (value.stage != "TutorTurn")
        ):
            raise ValueError("Request manifest does not match its saved generation")
