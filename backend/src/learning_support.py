"""Evidence-linked teaching hypotheses and deferrable review, separate from grades."""

import json
from uuid import uuid4

from pydantic import Field

from backend.src.curriculum import get_concept, now, require_unlocked
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.memory import digest
from backend.src.models import StrictModel
from backend.src.pedagogy import require_study_access


class GapAnnotation(StrictModel):
    annotation: str = Field(default="", max_length=2000)
    disputed: bool = False


class ReviewDeferral(StrictModel):
    deferred: bool


def assessed_gaps(connection, concept_id, attempt_id, items):
    concept = get_concept(connection, concept_id)
    for item in items:
        if item["correct"]:
            continue
        skill = item.get("skill", "apply")
        label = f"{concept['objective']} · {skill}"
        identifier = digest([concept["course_id"], concept_id, skill])[:32]
        connection.execute(
            "INSERT INTO learning_gaps VALUES (?, ?, ?, ?, ?, 'assessed', 'active', '', 0, ?, ?) ON CONFLICT(id) DO UPDATE SET status='active', updated_at=excluded.updated_at",
            (
                identifier,
                concept["course_id"],
                concept_id,
                label,
                "An objective test exposed a reasoning gap. Revisit the evidence and try a fresh application.",
                now(),
                now(),
            ),
        )
        evidence(
            connection,
            identifier,
            concept_id,
            "test",
            f"{attempt_id}:{item['question_id']}",
            {
                "attempt_id": attempt_id,
                "question_id": item["question_id"],
                "slot_id": item.get("slot_id", item["question_id"].split(":")[-1]),
                "prompt": item["prompt"],
                "reasoning": item["reasoning"],
            },
        )
    # Resolution occurs only inside a new graded submission, never an annotation.
    for gap in connection.execute(
        "SELECT * FROM learning_gaps WHERE course_id=? AND status='active'", (concept["course_id"],)
    ).fetchall():
        records = connection.execute(
            "SELECT * FROM gap_evidence WHERE gap_id=? AND kind='test'", (gap["id"],)
        ).fetchall()
        if not records or not any(r["concept_id"] == concept_id for r in records):
            continue
        unresolved = False
        for record in records:
            current = get_concept(connection, record["concept_id"])
            slot = json.loads(record["snapshot"])["slot_id"]
            if any(
                f.get("slot_id", f["question_id"].split(":")[-1]) == slot
                for f in json.loads(current["failed_questions"])
            ):
                unresolved = True
        tested_slots = {
            i.get("slot_id", i["question_id"].split(":")[-1]) for i in items if i["correct"]
        }
        relevant = {
            json.loads(r["snapshot"])["slot_id"] for r in records if r["concept_id"] == concept_id
        }
        if not unresolved and relevant & tested_slots:
            connection.execute(
                "UPDATE learning_gaps SET status='resolved', updated_at=? WHERE id=?",
                (now(), gap["id"]),
            )
            evidence(
                connection,
                gap["id"],
                concept_id,
                "test_success",
                attempt_id,
                {"attempt_id": attempt_id, "slots": sorted(tested_slots)},
            )


def evidence(connection, gap, concept, kind, reference, snapshot):
    connection.execute(
        "INSERT OR IGNORE INTO gap_evidence VALUES (?, ?, ?, ?, ?, ?, ?)",
        (uuid4().hex, gap, concept, kind, reference, encode(snapshot), now()),
    )


def hypotheses(connection, concept, message_id, values):
    for value in values:
        identifier = digest(
            [concept["course_id"], "hypothesis", value["label"].strip().casefold()]
        )[:32]
        connection.execute(
            "INSERT INTO learning_gaps VALUES (?, ?, ?, ?, ?, 'hypothesis', 'active', '', 0, ?, ?) ON CONFLICT(id) DO UPDATE SET explanation=excluded.explanation, updated_at=excluded.updated_at",
            (
                identifier,
                concept["course_id"],
                concept["id"],
                value["label"],
                value["explanation"],
                now(),
                now(),
            ),
        )
        evidence(
            connection,
            identifier,
            concept["id"],
            "discussion",
            str(message_id),
            {
                "message_id": message_id,
                "note": "Teaching hypothesis; model confidence does not establish mastery.",
            },
        )
        for linked in value["related_gap_ids"]:
            for record in connection.execute(
                "SELECT * FROM gap_evidence WHERE gap_id=? AND kind='test'", (linked,)
            ).fetchall():
                evidence(
                    connection,
                    identifier,
                    record["concept_id"],
                    "test",
                    record["reference"],
                    json.loads(record["snapshot"]),
                )


def list_gaps(database, concept_id):
    with database.connect() as connection:
        require_study_access(connection)
        concept = get_concept(connection, concept_id)
        require_unlocked(connection, concept)
        rows = connection.execute(
            "SELECT DISTINCT g.* FROM learning_gaps g LEFT JOIN gap_evidence e ON e.gap_id=g.id WHERE g.concept_id=? OR e.concept_id=? ORDER BY g.updated_at DESC",
            (concept_id, concept_id),
        ).fetchall()
        result = []
        for row in rows:
            records = connection.execute(
                "SELECT * FROM gap_evidence WHERE gap_id=? ORDER BY created_at", (row["id"],)
            ).fetchall()
            result.append(
                {
                    **dict(row),
                    "evidence": [
                        {
                            "kind": r["kind"],
                            "concept_id": r["concept_id"],
                            "reference": r["reference"],
                            "at": r["created_at"],
                            "details": json.loads(r["snapshot"]),
                        }
                        for r in records
                    ],
                }
            )
        return result


def annotate(database, identifier, value):
    with database.connect() as connection:
        require_study_access(connection)
        row = connection.execute("SELECT * FROM learning_gaps WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise DomainError("Learning gap not found.", 404)
        require_unlocked(connection, get_concept(connection, row["concept_id"]))
        connection.execute(
            "UPDATE learning_gaps SET annotation=?, disputed=?, updated_at=? WHERE id=?",
            (value.annotation, int(value.disputed), now(), identifier),
        )
    return {"saved": True, "assessment_unchanged": True}


def review_queue(database, settings, course_id, limit=3):
    from backend.src.learning import course_detail

    detail = course_detail(database, course_id)
    with database.connect() as connection:
        require_study_access(connection)
        concepts = connection.execute(
            "SELECT * FROM concepts WHERE course_id=? ORDER BY position", (course_id,)
        ).fetchall()
        deferrals = {
            r["concept_id"]: bool(r["deferred"])
            for r in connection.execute("SELECT * FROM review_deferrals")
        }
        items = []
        for c in concepts:
            failures = json.loads(c["failed_questions"])
            due = bool(c["mastered"] and c["next_review_at"] and c["next_review_at"] <= now())
            if not detail["progress"][c["id"]]["unlocked"] or not (failures or due):
                continue
            recent = connection.execute(
                "SELECT submitted_at, purpose FROM attempts WHERE course_id=? AND submitted_at IS NOT NULL AND EXISTS (SELECT 1 FROM json_each(questions) WHERE json_extract(value, '$.concept_id')=?) ORDER BY submitted_at DESC LIMIT 1",
                (course_id, c["id"]),
            ).fetchone()
            items.append(
                {
                    "concept_id": c["id"],
                    "title": c["title"],
                    "type": "remediation" if failures else "recall",
                    "reason": f"{len(failures)} unresolved assessed mistake(s); revisit the reasoning before another check."
                    if failures
                    else "Due for spaced retrieval after a previously successful check.",
                    "due_at": c["next_review_at"],
                    "deferred": deferrals.get(c["id"], False),
                    "last_check": dict(recent) if recent else None,
                    "interval_days": settings.review_days[
                        min(c["review_step"], len(settings.review_days) - 1)
                    ],
                    "next_success_interval_days": settings.review_days[
                        min(c["review_step"] + 1, len(settings.review_days) - 1)
                        if c["mastered"]
                        else 0
                    ],
                    "interval_rule": "Only successful due retrieval advances the interval. Failure resets it; same-day practice cannot extend it.",
                }
            )
    items.sort(key=lambda i: (i["deferred"], i["type"] != "remediation", i["due_at"] or ""))
    return {
        "total": len(items),
        "batch": [i for i in items if not i["deferred"]][:limit],
        "deferred": [i for i in items if i["deferred"]],
        "remaining": max(0, sum(not i["deferred"] for i in items) - limit),
    }


def defer_review(database, concept_id, value):
    with database.connect() as connection:
        require_study_access(connection)
        require_unlocked(connection, get_concept(connection, concept_id))
        connection.execute(
            "INSERT INTO review_deferrals VALUES (?, ?, ?) ON CONFLICT(concept_id) DO UPDATE SET deferred=excluded.deferred, updated_at=excluded.updated_at",
            (concept_id, int(value.deferred), now()),
        )
    return {"deferred": value.deferred, "progress_unchanged": True}
