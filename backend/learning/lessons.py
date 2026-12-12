"""Opening lessons, private preparation, stable evidence and targeted remediation."""

import json

from backend.assessment.questions import clear_lesson_bank, prepare_lesson_bank
from backend.database import encode
from backend.generation.engine import GenerationEngine
from backend.materials import (
    CITATION_RULES,
    cited_source_ids,
    clean_teaching,
    concept_sources,
    source_context,
    validate_citations,
    validate_teaching,
)
from backend.policy import assessment_load, get_concept, require_study_access, require_unlocked
from backend.schemas import Teaching, TutorReply


async def open_lesson(database, settings, provider_factory, research, concept_id):
    """Open an unlocked lesson and mark it introduced for this learner."""
    with database.connect() as connection:
        require_study_access(connection)
        require_unlocked(connection, get_concept(connection, concept_id))
    return await _load_or_generate_lesson(
        database, settings, provider_factory, research, concept_id, introduce=True
    )


async def prepare_lesson(database, settings, provider_factory, research, concept_id):
    """Prepare a queued, bounded prefetch target without opening or introducing it."""
    return await _load_or_generate_lesson(
        database, settings, provider_factory, research, concept_id, introduce=False
    )


async def _load_or_generate_lesson(
    database, settings, provider_factory, research, concept_id, *, introduce
):
    cached = None
    with database.connect() as connection:
        require_study_access(connection)
        concept = get_concept(connection, concept_id)
        if concept["lesson"]:
            if introduce:
                connection.execute("UPDATE concepts SET introduced = 1 WHERE id = ?", (concept_id,))
            cached = dict(concept)
        concept = dict(concept)
        goal = connection.execute(
            "SELECT goal FROM courses WHERE id = ?", (concept["course_id"],)
        ).fetchone()["goal"]
    if cached and not introduce:
        return None
    if cached:
        return await with_remediation(database, provider_factory, cached, goal)
    sources, warnings = await generation_evidence(database, settings, research, concept)
    provider = GenerationEngine(database, provider_factory(), concept_id)
    teaching = await provider.generate(
        """You are a careful educator. Teach ONLY the supplied concept at an appropriate
        level for this learner. Start with a clear, compact lesson, with examples and
        applications, then at most one natural opening question about what was taught. Do not introduce
        later concepts. Generate teaching content only; test questions are created
        separately. No human or model opinion can override the backend's test score.
        Return JSON.\n"""
        + CITATION_RULES,
        encode(
            {
                "goal": goal,
                "concept": {"title": concept["title"], "objective": concept["objective"]},
                "sources": source_context(sources),
            }
        ),
        Teaching,
        validator=lambda value: validate_teaching(value, sources),
    )
    bank, audit = await prepare_lesson_bank(database, provider, concept, teaching, sources)
    lesson_data = {**teaching.model_dump(), **bank.model_dump()}
    lesson_data["assessment_audit"] = audit.model_dump()
    lesson_data["warnings"] = warnings
    with database.connect() as connection:
        # Concurrent open requests may both generate, but the first saved bank wins.
        connection.execute("BEGIN IMMEDIATE")
        current = get_concept(connection, concept_id)
        if not current["lesson"]:
            connection.execute(
                "UPDATE concepts SET lesson = ?, introduced = ? WHERE id = ?",
                (encode(lesson_data), int(introduce), concept_id),
            )
        if introduce:
            connection.execute("UPDATE concepts SET introduced=1 WHERE id=?", (concept_id,))
        result = None if not introduce else public_lesson(get_concept(connection, concept_id))
    clear_lesson_bank(database, concept_id)
    return result


def public_lesson(concept):
    lesson = json.loads(concept["lesson"])
    load = assessment_load(lesson)
    lesson.pop("questions")
    lesson.pop("assessment_audit", None)
    clean_teaching(lesson)
    return {
        "concept_id": concept["id"],
        "title": concept["title"],
        **lesson,
        "assessment": load,
        "needs_remediation": bool(json.loads(concept["failed_questions"])),
    }


async def with_remediation(database, provider_factory, concept, goal):
    """After a failed answer, reopen with targeted teaching before the original lesson."""
    public = public_lesson(concept)
    if not json.loads(concept["failed_questions"]):
        return public
    if concept["remediation"]:
        public["remediation"] = json.loads(concept["remediation"])
        return public
    lesson = json.loads(concept["lesson"])
    with database.connect() as connection:
        sources = concept_sources(connection, concept, cited_source_ids(lesson))
    remediation = await GenerationEngine(database, provider_factory(), concept["id"]).generate(
        """Write a short targeted remedial lesson for this concept, not a repeat of the
        entire original lesson. Focus on the failed answers, the learner's reasoning,
        and the misconceptions they reveal. Explain the missing reasoning with a new
        worked example, then end with one Socratic application question. Stay within
        this concept. Never change scores or unlock progression. Return JSON.\n"""
        + CITATION_RULES,
        encode(
            {
                "goal": goal,
                "concept": concept["title"],
                "failed_items": json.loads(concept["failed_questions"]),
                "sources": source_context(sources),
            }
        ),
        TutorReply,
        validator=lambda value: validate_teaching(value, sources),
    )
    data = remediation.model_dump()
    validate_citations(data, sources)
    with database.connect() as connection:
        # Do not cache stale remediation if a concurrent test changed the failed items.
        connection.execute(
            "UPDATE concepts SET remediation = ? WHERE id = ? AND failed_questions = ?",
            (encode(data), concept["id"], concept["failed_questions"]),
        )
    public["remediation"] = data
    return public


async def generation_evidence(database, settings, research, concept):
    """Keep evidence stable across retries, even before a lesson is published."""
    if concept["generation_context"]:
        context = json.loads(concept["generation_context"])
        with database.connect() as connection:
            return concept_sources(connection, concept, set(context["source_ids"])), context[
                "warnings"
            ]
    with database.connect() as connection:
        policy = connection.execute(
            "SELECT source_policy FROM course_policies WHERE course_id=?", (concept["course_id"],)
        ).fetchone()
    external_allowed = settings.external_research and (not policy or policy[0] != "uploaded_only")
    external = (
        await research.search(concept["title"] + " " + concept["objective"])
        if external_allowed
        else []
    )
    warnings = []
    if not external_allowed:
        warnings.append("External research is disabled. This lesson uses the uploaded PDF only.")
    elif not external:
        warnings.append(
            "External research returned no evidence or was unavailable. This lesson uses the uploaded PDF only."
        )
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = get_concept(connection, concept["id"])
        if current["generation_context"]:
            context = json.loads(current["generation_context"])
        else:
            sources = concept_sources(connection, concept)
            for source in external:
                connection.execute(
                    "INSERT OR IGNORE INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        source["id"],
                        concept["course_id"],
                        source["title"],
                        source["kind"],
                        source["url"],
                        source["pages"],
                        source["warning"],
                    ),
                )
            context = {"source_ids": [s["id"] for s in sources + external], "warnings": warnings}
            connection.execute(
                "UPDATE concepts SET generation_context = ? WHERE id = ?",
                (encode(context), concept["id"]),
            )
        return concept_sources(connection, concept, set(context["source_ids"])), context["warnings"]


async def run_lesson_job(job, payload, factory, *, database, research, settings):
    operation = prepare_lesson if job["kind"] == "lesson_prefetch" else open_lesson
    await operation(database, settings, factory, research, job["owner_id"])
    with database.connect() as connection:
        concept = get_concept(connection, job["owner_id"])
        result = {"course_id": concept["course_id"], "concept_id": concept["id"]}

    return result
