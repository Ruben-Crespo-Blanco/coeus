"""Prerequisites, study/test access and scope selection without feature orchestration."""

import math
import re

from backend.errors import DomainError


def get_concept(connection, concept_id):
    concept = connection.execute(
        "SELECT concepts.* FROM concepts JOIN courses ON courses.id=concepts.course_id WHERE concepts.id=? AND courses.deleted_at IS NULL",
        (concept_id,),
    ).fetchone()
    if not concept:
        raise DomainError("Concept not found.", 404)
    return concept


def require_unlocked(connection, concept):
    blocked = connection.execute(
        "SELECT 1 FROM concepts WHERE course_id = ? AND position < ? AND mastered = 0 LIMIT 1",
        (concept["course_id"], concept["position"]),
    ).fetchone()
    if blocked:
        raise DomainError("Pass the preceding concept tests before accessing this lesson.", 403)


def scope_concepts(connection, course_id, scope, scope_id):
    if not connection.execute(
        "SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)
    ).fetchone():
        raise DomainError("Course not found.", 404)
    concepts = connection.execute(
        "SELECT * FROM concepts WHERE course_id = ? ORDER BY position", (course_id,)
    ).fetchall()
    if not concepts:
        raise DomainError("Course not found.", 404)
    if scope == "course":
        selected = concepts if scope_id == course_id else []
    elif scope == "concept":
        selected = [c for c in concepts if c["id"] == scope_id]
    else:
        selected = [
            c
            for c in concepts
            if scope_id
            == (
                f"{course_id}:chapter:{c['chapter_index']}"
                if scope == "chapter"
                else f"{course_id}:unit:{c['chapter_index']}:{c['unit_index']}"
            )
        ]
    if not selected:
        raise DomainError("Assessment scope not found in this course.", 404)
    return selected


def select_scope(connection, course_id, scope, scope_id):
    """Select material a learner may actually take a test on."""
    selected = scope_concepts(connection, course_id, scope, scope_id)
    for concept in selected:
        require_unlocked(connection, concept)
        if not concept["lesson"] or not concept["introduced"]:
            raise DomainError("Open each included lesson before taking this test.", 409)
    # Cumulative exams reinforce completed material; cannot bypass individual gates.
    if scope != "concept" and any(not c["mastered"] for c in selected):
        raise DomainError("Pass each concept before taking a cumulative test.", 403)
    return selected


def preparation_scope(connection, course_id, scope, scope_id):
    """Select generated material for an already authorized private preparation plan."""
    selected = scope_concepts(connection, course_id, scope, scope_id)
    if any(not concept["lesson"] for concept in selected):
        raise DomainError("Open each included lesson before taking this test.", 409)
    return selected


def assessment_load(lesson):
    if lesson.get("assessment_policy"):
        return lesson["assessment_policy"]
    words = sum(len(re.findall(r"\w+", section["text"])) for section in lesson["sections"])
    return {"word_count": words, "question_count": min(5, max(2, math.ceil(words / 250)))}


def require_study_access(connection):
    if connection.execute(
        "SELECT 1 FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL LIMIT 1"
    ).fetchone():
        raise DomainError(
            "Finish or leave the active test before opening study material or the teacher.", 423
        )


def authorize_job(connection, kind, owner, payload):
    """Apply ordinary study admission; bounded test/prefetch plans have their own owner."""
    if kind in {"lesson", "tutor", "quality", "visuals", "evaluation", "diagnostic"}:
        require_unlocked(connection, get_concept(connection, owner))
    if (
        kind == "diagnostic"
        and not connection.execute(
            "SELECT 1 FROM diagnostic_sessions WHERE id=? AND concept_id=? AND revision=? AND state='preparing'",
            (payload.get("session_id"), owner, payload.get("revision")),
        ).fetchone()
    ):
        raise DomainError("The diagnostic preparation is no longer current.", 409)
    if kind == "review":
        report = connection.execute(
            "SELECT concept_id FROM content_reports WHERE id=?", (owner,)
        ).fetchone()
        if not report:
            raise DomainError("Report not found.", 404)
        require_unlocked(connection, get_concept(connection, report[0]))
