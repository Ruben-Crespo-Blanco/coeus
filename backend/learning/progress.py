"""Course navigation, mastery/recall recording, assessed gaps and review queues."""

import json
from datetime import timedelta
from uuid import uuid4

from pydantic import Field

from backend.database import digest, encode
from backend.errors import DomainError
from backend.policy import get_concept, require_study_access, require_unlocked
from backend.runtime import utc_now
from backend.schemas import StrictModel


def course_detail(database, course_id):
    with database.connect() as connection:
        require_study_access(connection)
        course = connection.execute(
            "SELECT * FROM courses WHERE id = ? AND deleted_at IS NULL", (course_id,)
        ).fetchone()
        if not course:
            raise DomainError("Course not found.", 404)
        policy = connection.execute(
            "SELECT source_policy FROM course_policies WHERE course_id=?", (course_id,)
        ).fetchone()
        concepts = connection.execute(
            "SELECT * FROM concepts WHERE course_id = ? ORDER BY position", (course_id,)
        ).fetchall()
    plan = json.loads(course["plan"])
    unlocked = True
    progress = {}
    for concept in concepts:
        progress[concept["id"]] = {
            "unlocked": unlocked,
            "mastered": bool(concept["mastered"]),
            "introduced": bool(concept["introduced"]),
            "next_review_at": concept["next_review_at"],
            "needs_remediation": bool(json.loads(concept["failed_questions"])),
        }
        unlocked = unlocked and bool(concept["mastered"])
    return {
        "id": course_id,
        "goal": course["goal"],
        "source_policy": policy[0] if policy else "supplement",
        "created_at": course["created_at"],
        "plan": plan,
        "progress": progress,
    }


def next_activity(database, course_id):
    with database.connect() as connection:
        if not connection.execute(
            "SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)
        ).fetchone():
            raise DomainError("Course not found.", 404)
        concepts = connection.execute(
            "SELECT * FROM concepts WHERE course_id = ? ORDER BY position", (course_id,)
        ).fetchall()
        if not concepts:
            raise DomainError("Course not found.", 404)
        # Failed items first, then due recall, then new learning. Navigation stays free.
        deferred = {
            r[0]
            for r in connection.execute("SELECT concept_id FROM review_deferrals WHERE deferred=1")
        }
        for concept in concepts:
            if concept["id"] not in deferred and json.loads(concept["failed_questions"]):
                return {
                    "type": "remediation",
                    "concept_id": concept["id"],
                    "title": concept["title"],
                }
        due = [
            c
            for c in concepts
            if c["id"] not in deferred
            and c["mastered"]
            and c["next_review_at"]
            and c["next_review_at"] <= utc_now()
        ]
        if due:
            first = min(due, key=lambda c: c["next_review_at"])
            return {"type": "recall", "concept_id": first["id"], "title": first["title"]}
        for concept in concepts:
            if not concept["mastered"]:
                return {"type": "lesson", "concept_id": concept["id"], "title": concept["title"]}
        return {
            "type": "complete",
            "message": "All lessons passed for now. Revisit lessons or practice while waiting for recall.",
            "next_review_at": min(
                (
                    c["next_review_at"]
                    for c in concepts
                    if c["next_review_at"] and c["next_review_at"] > utc_now()
                ),
                default=None,
            ),
        }


def dashboard(database, settings, course_id):
    detail = course_detail(database, course_id)
    next_step = next_activity(database, course_id)
    reasons = {
        "remediation": "A previous test exposed gaps. Work through those mistakes, then demonstrate the same objective again.",
        "recall": "This previously passed topic is due for retrieval. Review checks retention without removing earned access.",
        "lesson": "This is the first lesson in the prerequisite sequence that has not passed its objective check.",
        "complete": "Every lesson has passed. Return for due recall; immediate passes alone are limited evidence of retention.",
    }
    with database.connect() as connection:
        require_study_access(connection)
        concepts = connection.execute(
            "SELECT * FROM concepts WHERE course_id=? ORDER BY position", (course_id,)
        ).fetchall()
        attempts = connection.execute(
            "SELECT * FROM attempts WHERE course_id=? AND submitted_at IS NOT NULL AND purpose != 'bank_practice' ORDER BY submitted_at DESC",
            (course_id,),
        ).fetchall()
    items = []
    for concept in concepts:
        progress = detail["progress"][concept["id"]]
        relevant = [
            (a, json.loads(a["result"]))
            for a in attempts
            if any(q["concept_id"] == concept["id"] for q in json.loads(a["questions"]))
        ]
        due = bool(
            progress["mastered"]
            and progress["next_review_at"]
            and progress["next_review_at"] <= utc_now()
        )
        state = (
            "Locked"
            if not progress["unlocked"]
            else "Needs review"
            if due or progress["needs_remediation"]
            else "Passed"
            if progress["mastered"]
            else "In progress"
            if progress["introduced"]
            else "Unlocked"
        )
        prior = [
            c["title"]
            for c in concepts
            if c["position"] < concept["position"] and not c["mastered"]
        ]
        delayed = sum(
            a["purpose"] in {"recall", "evaluation_delayed"}
            and any(c["concept_id"] == concept["id"] and c["passed"] for c in result["concepts"])
            for a, result in relevant
        )
        evidence = (
            "Evidence still limited: no successful delayed recall recorded."
            if not delayed
            else f"{delayed} successful delayed recall check(s); transfer and long-term retention remain uncertain."
        )
        items.append(
            {
                "concept_id": concept["id"],
                "title": concept["title"],
                "objective": concept["objective"],
                "state": state,
                "unlocked": progress["unlocked"],
                "passed": progress["mastered"],
                "evidence": evidence,
                "pending_mistakes": len(json.loads(concept["failed_questions"])),
                "blocked_by": prior,
                "recent_result": {
                    "attempt_id": relevant[0][0]["id"],
                    "at": relevant[0][0]["submitted_at"],
                    "score": next(
                        c["score"]
                        for c in relevant[0][1]["concepts"]
                        if c["concept_id"] == concept["id"]
                    ),
                }
                if relevant
                else None,
            }
        )
    return {
        "course_id": course_id,
        "items": items,
        "next": {**next_step, "reason": reasons[next_step["type"]]},
        "assessment_policy": {
            "threshold": settings.mastery_threshold,
            "scoring": "Every selected option must match the stored key. No partial credit. Each concept must meet the threshold independently.",
            "short_checks": "Short checks may require every answer to meet the threshold. Only objectively scored tests unlock progression.",
        },
    }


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
                utc_now(),
                utc_now(),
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
                (utc_now(), gap["id"]),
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
        (uuid4().hex, gap, concept, kind, reference, encode(snapshot), utc_now()),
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
                utc_now(),
                utc_now(),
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
            (value.annotation, int(value.disputed), utc_now(), identifier),
        )
    return {"saved": True, "assessment_unchanged": True}


def review_queue(database, settings, course_id, limit=3):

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
            due = bool(c["mastered"] and c["next_review_at"] and c["next_review_at"] <= utc_now())
            if not detail["progress"][c["id"]]["unlocked"] or not (failures or due):
                continue
            recent = connection.execute(
                "SELECT submitted_at, purpose FROM attempts WHERE course_id=? AND submitted_at IS NOT NULL AND purpose != 'bank_practice' AND EXISTS (SELECT 1 FROM json_each(questions) WHERE json_extract(value, '$.concept_id')=?) ORDER BY submitted_at DESC LIMIT 1",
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
        "next_review_at": min(
            (
                c["next_review_at"]
                for c in concepts
                if c["mastered"] and c["next_review_at"] and c["next_review_at"] > utc_now()
            ),
            default=None,
        ),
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
            (concept_id, int(value.deferred), utc_now()),
        )
    return {"deferred": value.deferred, "progress_unchanged": True}


def record_assessment_progress(connection, settings, attempt, by_concept, timestamp):
    """Record mastery, recall intervals and assessed gaps after deterministic grading."""
    attempt_id = attempt["id"]
    passed_concepts = []
    for concept_id, items in by_concept.items():
        concept = get_concept(connection, concept_id)
        score = sum(item["correct"] for item in items) / len(items)
        passed = score >= attempt["threshold"]
        tested_ids = {item["question_id"] for item in items}
        passed_slots = {item["slot_id"] for item in items if item["correct"]}
        failures = [
            item
            for item in json.loads(concept["failed_questions"])
            if item["question_id"] not in tested_ids
            and item.get("slot_id", item["question_id"].split(":")[-1]) not in passed_slots
        ]
        failures += [item for item in items if not item["correct"]]
        step = concept["review_step"]
        next_review = concept["next_review_at"]
        mastered = bool(concept["mastered"]) or passed
        # Only due retrieval extends the interval. Repeated same-day practice cannot.
        due = bool(concept["next_review_at"] and concept["next_review_at"] <= timestamp.isoformat())
        if passed and (not concept["mastered"] or due):
            if concept["mastered"]:
                step = min(step + 1, len(settings.review_days) - 1)
            next_review = (timestamp + timedelta(days=settings.review_days[step])).isoformat()
        elif not passed and concept["mastered"]:
            step = 0
            next_review = (timestamp + timedelta(days=settings.review_days[0])).isoformat()
        connection.execute(
            "UPDATE concepts SET mastered = ?, review_step = ?, next_review_at = ?, failed_questions = ?, remediation = NULL, tutor_state = ? WHERE id = ?",
            (
                int(mastered),
                step,
                next_review,
                encode(failures),
                "{}" if failures else concept["tutor_state"],
                concept_id,
            ),
        )

        assessed_gaps(connection, concept_id, attempt_id, items)
        passed_concepts.append(
            {
                "concept_id": concept_id,
                "score": score,
                "passed": passed,
                "mastered": mastered,
                "next_review_at": next_review,
            }
        )
    return passed_concepts
