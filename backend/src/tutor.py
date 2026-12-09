"""Socratic dialogue constrained to the requested, unlocked concept."""

import json
from uuid import uuid4

from backend.src.curriculum import CITATION_RULES, get_concept, now, require_unlocked
from backend.src.database import encode
from backend.src.errors import ContentValidationError, DomainError
from backend.src.memory import MemoryProvider
from backend.src.models import TutorTurn
from backend.src.pedagogy import clean_teaching, require_study_access
from backend.src.sources import (
    cited_source_ids,
    concept_sources,
    source_context,
    validate_citations,
)


def context_for_concept(connection, concept):
    course = connection.execute(
        "SELECT title, plan FROM courses WHERE id = ?", (concept["course_id"],)
    ).fetchone()
    chapter = json.loads(course["plan"])["chapters"][concept["chapter_index"]]
    unit = chapter["units"][concept["unit_index"]]
    return {
        "course_id": concept["course_id"],
        "course": course["title"],
        "chapter_id": chapter["id"],
        "chapter": chapter["title"],
        "unit_id": unit["id"],
        "unit": unit["title"],
        "concept_id": concept["id"],
        "concept": concept["title"],
        "objective": concept["objective"],
    }


def conversation(database, concept_id):
    with database.connect() as connection:
        require_study_access(connection)
        concept = get_concept(connection, concept_id)
        require_unlocked(connection, concept)
        rows = connection.execute(
            "SELECT * FROM messages WHERE concept_id = ? ORDER BY id", (concept_id,)
        ).fetchall()
        modes = {
            r[0]: r[1] for r in connection.execute("SELECT message_id, mode FROM message_modes")
        }
        result = {
            "context": context_for_concept(connection, concept),
            "tutor_state": json.loads(concept["tutor_state"]),
            "messages": [
                {
                    "id": row["id"],
                    "role": row["role"],
                    "status": row["status"],
                    "client_id": row["client_id"],
                    "mode": modes.get(row["id"], "auto"),
                    "created_at": row["created_at"],
                    "content": json.loads(row["body"])
                    if row["role"] == "assistant"
                    else row["body"],
                }
                for row in rows
            ],
        }
        for message in result["messages"]:
            if message["role"] == "assistant":
                clean_teaching(message["content"])
        return result


async def reply(database, provider, concept_id, text, client_id=None, mode="auto"):
    client_id = client_id or uuid4().hex
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_study_access(connection)
        concept = get_concept(connection, concept_id)
        require_unlocked(connection, concept)
        if not concept["introduced"] or not concept["lesson"]:
            raise DomainError("Open this lesson before asking the tutor.", 409)
        previous = connection.execute(
            "SELECT * FROM messages WHERE concept_id = ? AND client_id = ?", (concept_id, client_id)
        ).fetchone()
        if previous:
            if previous["body"] != text:
                raise DomainError("A message ID cannot be reused for different text.", 409)
            existing_reply = connection.execute(
                "SELECT body FROM messages WHERE reply_to = ?", (previous["id"],)
            ).fetchone()
            if existing_reply:
                return json.loads(existing_reply["body"])
            message_id = previous["id"]
            connection.execute("UPDATE messages SET status = 'pending' WHERE id = ?", (message_id,))
        else:
            message_id = connection.execute(
                "INSERT INTO messages (concept_id, role, body, created_at, client_id, status) VALUES (?, 'user', ?, ?, ?, 'pending')",
                (concept_id, text, now(), client_id),
            ).lastrowid
        saved_mode = connection.execute(
            "SELECT mode FROM message_modes WHERE message_id=?", (message_id,)
        ).fetchone()
        if saved_mode:
            mode = saved_mode[0]
        else:
            connection.execute("INSERT INTO message_modes VALUES (?, ?)", (message_id, mode))
        lesson = json.loads(concept["lesson"])
        failures = json.loads(concept["failed_questions"])
        sources = concept_sources(connection, concept, cited_source_ids(lesson))
        messages = connection.execute(
            "SELECT role, body FROM messages WHERE concept_id = ? AND id != ? ORDER BY id DESC LIMIT 20",
            (concept_id, message_id),
        ).fetchall()
        goal = connection.execute(
            "SELECT goal FROM courses WHERE id = ?", (concept["course_id"],)
        ).fetchone()["goal"]
        state = json.loads(concept["tutor_state"])
        context = context_for_concept(connection, concept)
        candidates = connection.execute(
            "SELECT id, label, explanation FROM learning_gaps WHERE course_id=? AND status='active' ORDER BY updated_at DESC LIMIT 20",
            (concept["course_id"],),
        ).fetchall()
        context["learning_gaps"] = [dict(g) for g in candidates]
        recent = connection.execute(
            "SELECT result FROM attempts WHERE course_id=? AND submitted_at IS NOT NULL AND EXISTS (SELECT 1 FROM json_each(questions) WHERE json_extract(value, '$.concept_id')=?) ORDER BY submitted_at DESC LIMIT 3",
            (concept["course_id"], concept_id),
        ).fetchall()
        context["recent_checks"] = [
            {"score": c["score"], "passed": c["passed"]}
            for r in recent
            for c in json.loads(r["result"])["concepts"]
            if c["concept_id"] == concept_id
        ]
    try:
        result = await generate_turn(
            database,
            provider,
            concept_id,
            text,
            goal,
            lesson,
            failures,
            sources,
            messages,
            state,
            context,
            mode,
        )
    except Exception:
        with database.connect() as connection:
            connection.execute("UPDATE messages SET status = 'failed' WHERE id = ?", (message_id,))
        raise
    data = result.model_dump()
    assessment = data["understanding"]
    ready = (
        set(assessment["demonstrated"]) == {"explain", "apply", "reason"}
        and not assessment["remaining_gaps"]
        and not data["issues"]
    )
    data["next_action"] = "take_test" if ready else "continue_discussion"
    if ready:
        data["test_recommendation"] = (
            "You’ve demonstrated explanation, application, and reasoning. Take the test to check your understanding and unlock the next step."
        )
    new_state = {**assessment, "ready_for_test": ready, "teaching_mode": mode, "updated_at": now()}
    data["teaching_mode"] = mode
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing_reply = connection.execute(
            "SELECT body FROM messages WHERE reply_to = ?", (message_id,)
        ).fetchone()
        if existing_reply:
            return json.loads(existing_reply["body"])
        connection.execute(
            "INSERT INTO messages (concept_id, role, body, created_at, reply_to) VALUES (?, 'assistant', ?, ?, ?)",
            (concept_id, encode(data), now(), message_id),
        )
        connection.execute("UPDATE messages SET status = 'answered' WHERE id = ?", (message_id,))
        connection.execute(
            "DELETE FROM drafts WHERE kind='chat' AND target_id=? AND json_extract(data, '$.client_id')=?",
            (concept_id, client_id),
        )
        connection.execute(
            "UPDATE concepts SET tutor_state = ? WHERE id = ?", (encode(new_state), concept_id)
        )
        from backend.src.learning_support import hypotheses

        hypotheses(connection, concept, message_id, assessment["hypotheses"])
    return data


async def generate_turn(
    database,
    provider,
    concept_id,
    text,
    goal,
    lesson,
    failures,
    sources,
    messages,
    state,
    context,
    mode="auto",
):
    provider = provider() if callable(provider) else provider

    def validate_turn(value):
        clean_teaching(value)
        validate_citations(value, sources)
        understanding = value["understanding"]
        allowed_gaps = {g["id"] for g in context.get("learning_gaps", [])}
        if any(not set(h["related_gap_ids"]) <= allowed_gaps for h in understanding["hypotheses"]):
            raise ContentValidationError(
                [{"type": "gap_reference", "message": "Link only supplied learning gap IDs."}]
            )
        if value["text"].count("?") > 1:
            raise ContentValidationError(
                [
                    {
                        "type": "question_density",
                        "message": "Ask at most one focused question; combine criteria when the learner already demonstrated them.",
                    }
                ]
            )
        ready = (
            set(understanding["demonstrated"]) == {"explain", "apply", "reason"}
            and not understanding["remaining_gaps"]
            and not value["issues"]
        )
        if ready and value["text"].rstrip().endswith("?"):
            raise ContentValidationError(
                [
                    {
                        "path": ["text"],
                        "type": "unnecessary_question",
                        "message": "The learner is ready for testing. End with a clear test recommendation, not another question.",
                    }
                ]
            )

    return await MemoryProvider(database, provider, concept_id).generate(
        """You are a Socratic tutor. The learner has read the lesson. Ask one focused
        question at a time about covered material; adapt difficulty to their reasoning.
        Prioritize the supplied failed test items and misconceptions, including the
        learner's explanations. Explain when asked or when hints do not help, then
        check understanding with a new application. Stay within this concept; defer
        requests for later material until the backend unlocks it. Never claim to pass
        a learner, change progress, or unlock anything. Only backend-graded tests can.
        Guide a finite progression: first check explanation in the learner's own words,
        then application to a new example, then reasoning about why an approach works
        or why an alternative fails. Track this with understanding.demonstrated and
        remaining_gaps. Credit only abilities evidenced in the learner's actual replies,
        never politeness, a claim to understand, your own explanations, or requests to
        skip ahead. Carry prior demonstrated understanding forward, but revise it if
        new mistakes appear. Keep a compact factual summary so earlier reasoning is
        not forgotten when the conversation grows. Focus on the current objective.
        Once explain, apply and reason are demonstrated with no substantive gaps,
        stop routine questioning and clearly encourage taking the objective test.
        Do not append another Socratic question in that state. Answer voluntary follow-up
        questions directly; reopen teaching only if they reveal a specific gap.
        Adapt using recent objective checks and actual learner reasoning. In auto
        mode, scaffold specific errors with a worked example; extend to a harder
        application only when demonstrated understanding supports it. Brief mode
        requests a concise direct explanation, example mode a worked example, and
        challenge mode one deeper application within the current objective. These
        modes cannot change scored question counts, gates, thresholds, or the plan.
        Do not force extra questions merely to fill a checklist. One explanation
        can demonstrate several criteria. Suggest lesson-size concerns as advisory
        teaching notes rather than restructuring the course. Hypotheses are revisable
        explanations of errors, not ability labels. Link related supplied learning
        gap IDs only when evidence suggests the same cause across topics; never
        accept a learner's disputed annotation as proof that an assessed error is gone.
        You cannot browse: all factual claims must use supplied evidence. Explicitly
        flag insufficient evidence and contradictions. Return JSON.\n"""
        + CITATION_RULES,
        encode(
            {
                "goal": goal,
                "concept": context["concept"],
                "context": context,
                "objective": context.get("objective", ""),
                "previous_understanding": state,
                "teaching_mode": mode,
                "lesson": lesson["sections"],
                "opening_question": lesson["socratic_question"],
                "failed_items": failures,
                "sources": source_context(sources),
                "conversation": [
                    {"role": row["role"], "content": row["body"]} for row in reversed(messages)
                ],
                "learner_message": text,
            }
        ),
        TutorTurn,
        validator=validate_turn,
    )
