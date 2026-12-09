"""Deterministic access, assessment, remediation, and spaced recall policies."""

import json
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.src.assessment import choose_items
from backend.src.curriculum import get_concept, now, require_unlocked
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.pedagogy import assessment_load, require_study_access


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


def select_scope(connection, course_id, scope, scope_id):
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
    for concept in selected:
        require_unlocked(connection, concept)
        if not concept["introduced"] or not concept["lesson"]:
            raise DomainError("Open each included lesson before taking this test.", 409)
    # Cumulative exams reinforce completed material; cannot bypass individual gates.
    if scope != "concept" and any(not c["mastered"] for c in selected):
        raise DomainError("Pass each concept before taking a cumulative test.", 403)
    return selected


def public_attempt(attempt):
    questions = json.loads(attempt["questions"])
    return {
        "id": attempt["id"],
        "course_id": attempt["course_id"],
        "scope": attempt["scope"],
        "scope_id": attempt["scope_id"],
        "purpose": attempt["purpose"],
        "evaluation": attempt["purpose"].startswith("evaluation_"),
        "threshold": attempt["threshold"],
        "instructions": "Select every correct option. Exact-set scoring; no partial credit. Reasoning helps your tutor but does not affect the score.",
        "questions": [
            {
                "id": q["id"],
                "concept_id": q["concept_id"],
                "prompt": q["prompt"],
                "options": q["options"],
                "item_version_id": q.get("item_version_id", q["id"]),
                "item_version": q.get("item_version", 1),
                "objective": q.get("objective", ""),
                "skill": q.get("skill", "apply"),
            }
            for q in questions
        ],
    }


def start_exam(database, settings, course_id, request):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling') LIMIT 1"
        ).fetchone():
            raise DomainError(
                "Finish or cancel the current generation jobs before starting a test.", 409
            )
        pending = connection.execute(
            "SELECT * FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL ORDER BY issued_at LIMIT 1"
        ).fetchone()
        if pending:
            if (
                pending["course_id"] == course_id
                and pending["scope"] == request.scope
                and pending["scope_id"] == request.scope_id
            ):
                return public_attempt(pending)
            raise DomainError("Finish or leave the active test before starting another.", 409)
        concepts = select_scope(connection, course_id, request.scope, request.scope_id)
        if request.purpose == "recall":
            if request.scope != "concept" or not concepts[0]["mastered"]:
                raise DomainError("Recall tests target one previously mastered concept.")
            if not concepts[0]["next_review_at"] or concepts[0]["next_review_at"] > now():
                raise DomainError("This concept is not due for recall yet.", 409)
        pending = connection.execute(
            "SELECT * FROM attempts WHERE course_id = ? AND scope = ? AND scope_id = ? AND submitted_at IS NULL AND cancelled_at IS NULL",
            (course_id, request.scope, request.scope_id),
        ).fetchone()
        if pending:
            return public_attempt(pending)
        # Select checked versions, preferring unseen scenarios within fixed slots.
        questions = []
        for concept in concepts:
            lesson = json.loads(concept["lesson"])
            count = (
                2
                if request.purpose == "recall" or request.scope == "unit"
                else 1
                if request.scope in {"chapter", "course"}
                else assessment_load(lesson)["question_count"]
            )
            questions.extend(choose_items(connection, concept, count))
        random.SystemRandom().shuffle(questions)
        attempt_id = uuid4().hex
        connection.execute(
            "INSERT INTO attempts (id, course_id, scope, scope_id, purpose, questions, threshold, issued_at, submitted_at, result) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)",
            (
                attempt_id,
                course_id,
                request.scope,
                request.scope_id,
                request.purpose,
                encode(questions),
                settings.mastery_threshold,
                now(),
            ),
        )
        return public_attempt(
            connection.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        )


def submit_exam(database, settings, attempt_id, submission):
    with database.connect() as connection:
        # Serialize submissions: replay/concurrent submissions must never increment recall twice.
        connection.execute("BEGIN IMMEDIATE")
        attempt = connection.execute(
            "SELECT * FROM attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        if not attempt:
            raise DomainError("Test attempt not found.", 404)
        if attempt["submitted_at"]:
            raise DomainError("This attempt was already submitted. Start a new test to retry.", 409)
        if attempt["cancelled_at"]:
            raise DomainError(
                "This test was left without submission. Start a new test to retry.", 409
            )
        questions = json.loads(attempt["questions"])
        answers = {answer.question_id: answer for answer in submission.answers}
        if len(answers) != len(submission.answers) or set(answers) != {q["id"] for q in questions}:
            raise DomainError(
                "Submit exactly one answer for every issued question, without duplicates or extra questions."
            )
        by_concept = defaultdict(list)
        feedback = []
        for question in questions:
            answer = answers[question["id"]]
            selected = set(answer.selected_option_ids)
            if len(selected) != len(answer.selected_option_ids) or not selected <= {
                o["id"] for o in question["options"]
            }:
                raise DomainError(
                    "Selected choices must be unique and belong to the issued question."
                )
            correct = selected == set(question["correct_option_ids"])
            item = {
                "question_id": question["id"],
                "concept_id": question["concept_id"],
                "prompt": question["prompt"],
                "options": question["options"],
                "correct": correct,
                "selected_option_ids": answer.selected_option_ids,
                "correct_option_ids": question["correct_option_ids"],
                "reasoning": answer.reasoning,
                "explanation": question["explanation"],
                "slot_id": question.get("slot_id", question["id"].split(":")[-1]),
                "item_version_id": question.get("item_version_id", question["id"]),
                "item_version": question.get("item_version", 1),
                "objective": question.get("objective", ""),
                "skill": question.get("skill", "apply"),
            }
            feedback.append(item)
            by_concept[question["concept_id"]].append(item)
        if attempt["purpose"].startswith("evaluation_"):
            score = sum(item["correct"] for item in feedback) / len(feedback)
            result = {
                "attempt_id": attempt_id,
                "evaluation": True,
                "phase": attempt["purpose"][11:],
                "score": score,
                "passed": score >= attempt["threshold"],
                "threshold": attempt["threshold"],
                "concepts": [
                    {
                        "concept_id": identifier,
                        "score": sum(i["correct"] for i in items) / len(items),
                        "passed": sum(i["correct"] for i in items) / len(items)
                        >= attempt["threshold"],
                    }
                    for identifier, items in by_concept.items()
                ],
                "feedback": feedback,
                "submitted_at": now(),
            }
            connection.execute(
                "UPDATE attempts SET submitted_at=?,result=? WHERE id=?",
                (result["submitted_at"], encode(result), attempt_id),
            )
            connection.execute(
                "DELETE FROM drafts WHERE kind='test' AND target_id=?", (attempt_id,)
            )
            return result
        passed_concepts = []
        timestamp = datetime.now(timezone.utc)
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
            due = bool(
                concept["next_review_at"] and concept["next_review_at"] <= timestamp.isoformat()
            )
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
            from backend.src.learning_support import assessed_gaps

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
        score = sum(item["correct"] for item in feedback) / len(feedback)
        result = {
            "attempt_id": attempt_id,
            "score": score,
            "passed": all(c["passed"] for c in passed_concepts),
            "threshold": attempt["threshold"],
            "concepts": passed_concepts,
            "feedback": feedback,
            "submitted_at": timestamp.isoformat(),
        }
        connection.execute(
            "UPDATE attempts SET submitted_at = ?, result = ? WHERE id = ?",
            (timestamp.isoformat(), encode(result), attempt_id),
        )
        connection.execute("DELETE FROM drafts WHERE kind='test' AND target_id=?", (attempt_id,))
        return result


def active_exam(database):
    with database.connect() as connection:
        row = connection.execute(
            "SELECT * FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL ORDER BY issued_at LIMIT 1"
        ).fetchone()
        return public_attempt(row) if row else None


def leave_exam(database, attempt_id):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row:
            raise DomainError("Test not found.", 404)
        if row["submitted_at"]:
            raise DomainError("This test was already submitted.", 409)
        connection.execute("UPDATE attempts SET cancelled_at = ? WHERE id = ?", (now(), attempt_id))
        connection.execute("DELETE FROM drafts WHERE kind='test' AND target_id=?", (attempt_id,))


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
            and c["next_review_at"] <= now()
        ]
        if due:
            first = min(due, key=lambda c: c["next_review_at"])
            return {"type": "recall", "concept_id": first["id"], "title": first["title"]}
        for concept in concepts:
            if not concept["mastered"]:
                return {"type": "lesson", "concept_id": concept["id"], "title": concept["title"]}
        return {
            "type": "complete",
            "message": "All concepts passed. Revisit lessons or return for due recall.",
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
            "SELECT * FROM attempts WHERE course_id=? AND submitted_at IS NOT NULL ORDER BY submitted_at DESC",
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
            and progress["next_review_at"] <= now()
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
