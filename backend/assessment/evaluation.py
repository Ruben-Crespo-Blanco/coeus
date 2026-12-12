"""Held-out learning evaluation banks and their separate attempts."""

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from pydantic import Field

from backend.assessment.attempts import public_attempt
from backend.assessment.items import near_duplicate, validate_quality
from backend.database import encode
from backend.errors import ContentValidationError, DomainError
from backend.generation.engine import GenerationEngine
from backend.materials import (
    CITATION_RULES,
    cited_source_ids,
    concept_sources,
    source_context,
    validate_citations,
)
from backend.policy import get_concept, require_study_access, require_unlocked
from backend.runtime import utc_now
from backend.schemas import QuestionBank, StrictModel, VariantAudit

PHASES = ("immediate", "delayed", "transfer")


class EvaluationBank(StrictModel):
    immediate: QuestionBank
    delayed: QuestionBank
    transfer: QuestionBank


class EvaluationRequest(StrictModel):
    delay_days: int = Field(default=3, ge=1, le=60)


class TimePreference(StrictModel):
    enabled: bool


class Heartbeat(StrictModel):
    session_id: str = Field(min_length=1, max_length=80)
    sequence: int = Field(ge=1)
    seconds: int = Field(ge=0, le=30)


async def generate(database, factory, concept_id, delay_days):
    with database.connect() as c:
        require_study_access(c)
        concept = get_concept(c, concept_id)
        require_unlocked(c, concept)
        existing = c.execute(
            "SELECT id FROM evaluations WHERE concept_id=?", (concept_id,)
        ).fetchone()
        if existing:
            old = c.execute(
                "SELECT delay_days FROM evaluations WHERE id=?", (existing[0],)
            ).fetchone()[0]
            if old != delay_days:
                raise DomainError(
                    "This lesson already has a fixed single-use evaluation protocol. Its delay cannot be changed.",
                    409,
                )
            return {"evaluation_id": existing[0], "concept_id": concept_id}
        if not concept["lesson"]:
            raise DomainError("Open the lesson before creating an evaluation.", 409)
        lesson = json.loads(concept["lesson"])
        sources = concept_sources(c, concept, cited_source_ids(lesson))
        previous = [q["prompt"] for q in lesson["questions"]] + [
            json.loads(r[0])["prompt"]
            for r in c.execute(
                "SELECT question FROM assessment_items WHERE concept_id=?", (concept_id,)
            )
        ]
    provider = GenerationEngine(database, factory(), concept_id)

    def validate(value):
        validate_citations(value, sources)
        seen = list(previous)
        for phase in PHASES:
            questions = value[phase]["questions"]
            validate_quality(questions)
            if phase == "transfer" and any(q["skill"] != "transfer" for q in questions):
                raise ContentValidationError(
                    [
                        {
                            "type": "transfer_coverage",
                            "message": "Transfer-form items must require transfer to a new scenario.",
                        }
                    ]
                )
            if len(questions) != 2:
                raise ContentValidationError(
                    [
                        {
                            "type": "evaluation_count",
                            "message": "Each phase needs exactly two questions.",
                        }
                    ]
                )
            for q in questions:
                if any(near_duplicate(q["prompt"], p) for p in seen):
                    raise ContentValidationError(
                        [
                            {
                                "type": "held_out_duplicate",
                                "message": "Use distinct, unseen reasoning scenarios across all evaluation forms and ordinary practice.",
                            }
                        ]
                    )
                seen.append(q["prompt"])

    bank = await provider.generate(
        "Create three held-out evaluation forms for this same unlocked objective: immediate understanding, delayed recall, and transfer to new scenarios. Exactly two independently solvable questions per form. No repeated scenarios or near-duplicates across forms or ordinary practice. These are personal observations, not standardized tests or proof of a causal benefit. Do not lower difficulty or introduce locked objectives. Return JSON.\n"
        + CITATION_RULES,
        encode(
            {
                "objective": concept["objective"],
                "lesson": lesson["sections"],
                "previous_prompts": previous,
                "sources": source_context(sources),
            }
        ),
        EvaluationBank,
        validator=validate,
    )
    audits = {}
    for phase in PHASES:
        questions = bank.model_dump()[phase]["questions"]

        def verify(value):
            validate_citations(value, sources)
            answers = {a["question_id"]: a for a in value["answers"]}
            if set(answers) != {q["id"] for q in questions} or any(
                answers[q["id"]]["ambiguous"]
                or not all(
                    answers[q["id"]][field]
                    for field in ("objective_matches", "skill_matches", "difficulty_matches")
                )
                or set(answers[q["id"]]["correct_option_ids"]) != set(q["correct_option_ids"])
                for q in questions
            ):
                provider.reject_stage("EvaluationBank")
                raise ContentValidationError(
                    [
                        {
                            "type": "evaluation_audit",
                            "message": "Independent solving rejected an evaluation key or ambiguous item.",
                        }
                    ]
                )

        audited = await provider.generate(
            "Independently solve the supplied evaluation questions from evidence. The author key is withheld. Flag ambiguity or unsupported answers. Verify that each question covers the supplied objective, matches its required phase skill, and has suitable comparable difficulty. Do not trust the author's tags. Return JSON.\n"
            + CITATION_RULES,
            encode(
                {
                    "phase": phase,
                    "objective": concept["objective"],
                    "required_skills": {q["id"]: q["skill"] for q in questions},
                    "questions": [
                        {k: q[k] for k in ("id", "prompt", "options")} for q in questions
                    ],
                    "sources": source_context(sources),
                }
            ),
            VariantAudit,
            validator=verify,
        )
        audits[phase] = audited.model_dump()
    identifier = uuid4().hex
    with database.connect() as c:
        require_study_access(c)
        c.execute(
            "INSERT INTO evaluations VALUES (?, ?, ?, ?, ?, ?)",
            (identifier, concept_id, delay_days, bank.model_dump_json(), encode(audits), utc_now()),
        )
    return {"evaluation_id": identifier, "concept_id": concept_id}


def protocols(database, concept_id):
    with database.connect() as c:
        require_study_access(c)
        require_unlocked(c, get_concept(c, concept_id))
        result = []
        for row in c.execute("SELECT * FROM evaluations WHERE concept_id=?", (concept_id,)):
            phases = {}
            for r in c.execute(
                "SELECT e.phase,a.* FROM evaluation_attempts e JOIN attempts a ON a.id=e.attempt_id WHERE e.evaluation_id=?",
                (row["id"],),
            ):
                phases[r["phase"]] = {
                    "issued": True,
                    "submitted_at": r["submitted_at"],
                    "left": bool(r["cancelled_at"]),
                    "score": json.loads(r["result"])["score"] if r["result"] else None,
                }
            immediate = phases.get("immediate", {}).get("submitted_at")
            due = (
                (datetime.fromisoformat(immediate) + timedelta(days=row["delay_days"])).isoformat()
                if immediate
                else None
            )
            measured = c.execute(
                "SELECT SUM(seconds) FROM study_sessions WHERE concept_id=?", (concept_id,)
            ).fetchone()[0]
            result.append(
                {
                    "id": row["id"],
                    "delay_days": row["delay_days"],
                    "due_at": due,
                    "phases": phases,
                    "active_seconds": measured,
                    "notice": "Single-use personal evaluation; missing observations are not successes. These trends cannot establish causation or standardized proficiency.",
                }
            )
        return result


def start(database, settings, identifier, phase):

    if phase not in PHASES:
        raise DomainError("Unknown evaluation phase.")
    with database.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM evaluations WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise DomainError("Evaluation not found.", 404)
        concept = get_concept(c, row["concept_id"])
        require_unlocked(c, concept)
        previous = c.execute(
            "SELECT a.* FROM evaluation_attempts e JOIN attempts a ON a.id=e.attempt_id WHERE e.evaluation_id=? AND e.phase=?",
            (identifier, phase),
        ).fetchone()
        if previous:
            if not previous["submitted_at"] and not previous["cancelled_at"]:
                return public_attempt(previous, c)
            raise DomainError(
                "This single-use phase was already issued. Missing or completed observations are retained; they cannot be retaken for a better score.",
                409,
            )
        require_study_access(c)
        if c.execute(
            "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling')"
        ).fetchone():
            raise DomainError("Finish generation before starting an evaluation.", 409)
        if phase != "immediate":
            prerequisite = "immediate" if phase == "delayed" else "delayed"
            completed = c.execute(
                "SELECT a.submitted_at FROM evaluation_attempts e JOIN attempts a ON a.id=e.attempt_id WHERE e.evaluation_id=? AND e.phase=?",
                (identifier, prerequisite),
            ).fetchone()
            if not completed or not completed[0]:
                raise DomainError("Complete the preceding evaluation phase first.", 409)
            if phase == "delayed" and datetime.now(timezone.utc) < datetime.fromisoformat(
                completed[0]
            ) + timedelta(days=row["delay_days"]):
                raise DomainError("The delayed-recall observation is not due yet.", 409)
        questions = json.loads(row["banks"])[phase]["questions"]
        for q in questions:
            q.update(
                id=f"{identifier}:{phase}:{q['id']}",
                concept_id=concept["id"],
                objective=concept["objective"],
            )
        attempt = uuid4().hex
        c.execute(
            "INSERT INTO attempts (id,course_id,scope,scope_id,purpose,questions,threshold,issued_at) VALUES (?,?,'concept',?,?,?,?,?)",
            (
                attempt,
                concept["course_id"],
                concept["id"],
                "evaluation_" + phase,
                encode(questions),
                settings.mastery_threshold,
                utc_now(),
            ),
        )
        c.execute("INSERT INTO evaluation_attempts VALUES (?,?,?)", (attempt, identifier, phase))
        return public_attempt(
            c.execute("SELECT * FROM attempts WHERE id=?", (attempt,)).fetchone(), c
        )


def time_enabled(connection):
    row = connection.execute("SELECT data FROM app_state WHERE key='study-time-consent'").fetchone()
    return bool(row and json.loads(row[0]).get("enabled"))


def heartbeat(database, concept_id, value):
    with database.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        concept = get_concept(c, concept_id)
        require_unlocked(c, concept)
        if not time_enabled(c):
            raise DomainError("Active study-time measurement is not enabled.", 409)
        if not concept["introduced"]:
            raise DomainError("Open this lesson first.", 409)
        row = c.execute("SELECT * FROM study_sessions WHERE id=?", (value.session_id,)).fetchone()
        if row and row["concept_id"] != concept_id:
            raise DomainError("Session belongs to a different lesson.", 409)
        if row and value.sequence <= row["sequence"]:
            return {"recorded": 0}
        seconds = (
            min(
                value.seconds,
                max(
                    0,
                    int(
                        (
                            datetime.now(timezone.utc) - datetime.fromisoformat(row["last_seen"])
                        ).total_seconds()
                    ),
                ),
            )
            if row
            else 0
        )
        c.execute(
            "INSERT INTO study_sessions VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,seconds=study_sessions.seconds+excluded.seconds,sequence=excluded.sequence",
            (value.session_id, concept_id, utc_now(), seconds, value.sequence),
        )
    return {"recorded": seconds}


async def run_evaluation_job(job, payload, factory, *, database):
    result = await generate(database, factory, job["owner_id"], payload.get("delay_days", 3))

    return result
