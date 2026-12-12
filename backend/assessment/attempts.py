"""Deterministic question snapshots, exact-set grading and attempt lifecycle."""

import json
import random
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from backend.assessment.items import choose_items
from backend.database import encode
from backend.errors import DomainError
from backend.learning.progress import record_assessment_progress
from backend.policy import assessment_load
from backend.runtime import utc_now


def attempt_context(connection, attempt):
    """Only public course titles cross the active-test boundary, never study content."""
    course = connection.execute(
        "SELECT title,plan FROM courses WHERE id=?", (attempt["course_id"],)
    ).fetchone()
    plan = json.loads(course["plan"])
    path = []
    for chapter in plan["chapters"]:
        if attempt["scope"] == "chapter" and chapter["id"] == attempt["scope_id"]:
            path = [chapter["title"]]
        for unit in chapter["units"]:
            if attempt["scope"] == "unit" and unit["id"] == attempt["scope_id"]:
                path = [chapter["title"], unit["title"]]
            for concept in unit["concepts"]:
                if attempt["scope"] == "concept" and concept["id"] == attempt["scope_id"]:
                    path = [chapter["title"], unit["title"], concept["title"]]
    return {"course": course["title"], "path": path}


def public_attempt(attempt, connection):
    questions = json.loads(attempt["questions"])
    return {
        "id": attempt["id"],
        "course_id": attempt["course_id"],
        "context": attempt_context(connection, attempt),
        "scope": attempt["scope"],
        "scope_id": attempt["scope_id"],
        "purpose": attempt["purpose"],
        "evaluation": attempt["purpose"].startswith("evaluation_"),
        "bank_practice": attempt["purpose"] == "bank_practice",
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


def create_attempt(
    connection, settings, course_id, request, concepts, preparation, practice_questions
):
    """Select fixed coverage and save the exact question snapshot that will be graded."""
    # Fixed coverage, newly authored versions; historical items are practice only.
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
        if request.purpose == "bank_practice":
            pool = practice_questions.get(concept["id"], [])
            if not pool:
                raise DomainError(
                    "No previously seen questions are available for this lesson yet.", 409
                )
            questions.extend(random.SystemRandom().sample(pool, min(count, len(pool))))
        else:
            questions.extend(
                choose_items(
                    connection,
                    concept,
                    count,
                    prepared_ids=preparation["items"].get(concept["id"], []),
                )
            )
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
            utc_now(),
        ),
    )
    return public_attempt(
        connection.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone(),
        connection,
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
        if attempt["purpose"].startswith("evaluation_") or attempt["purpose"] == "bank_practice":
            score = sum(item["correct"] for item in feedback) / len(feedback)
            result = {
                "attempt_id": attempt_id,
                "evaluation": attempt["purpose"].startswith("evaluation_"),
                "bank_practice": attempt["purpose"] == "bank_practice",
                "phase": attempt["purpose"][11:]
                if attempt["purpose"].startswith("evaluation_")
                else None,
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
                "submitted_at": utc_now(),
            }
            connection.execute(
                "UPDATE attempts SET submitted_at=?,result=? WHERE id=?",
                (result["submitted_at"], encode(result), attempt_id),
            )
            connection.execute(
                "DELETE FROM drafts WHERE kind='test' AND target_id=?", (attempt_id,)
            )
            return result
        timestamp = datetime.now(timezone.utc)
        passed_concepts = record_assessment_progress(
            connection, settings, attempt, by_concept, timestamp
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
        return public_attempt(row, connection) if row else None


def leave_exam(database, attempt_id):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row:
            raise DomainError("Test not found.", 404)
        if row["submitted_at"]:
            raise DomainError("This test was already submitted.", 409)
        connection.execute(
            "UPDATE attempts SET cancelled_at = ? WHERE id = ?", (utc_now(), attempt_id)
        )
        connection.execute("DELETE FROM drafts WHERE kind='test' AND target_id=?", (attempt_id,))
