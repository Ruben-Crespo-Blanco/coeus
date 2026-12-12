"""Reuse deliberate assistance contracts on immutable open-practice submissions."""

import json
from uuid import uuid4

from backend.database import encode
from backend.errors import DomainError
from backend.generation.engine import GenerationEngine
from backend.learning import assistance, practice
from backend.learning.diagnostics import evidence
from backend.materials import source_context
from backend.runtime import utc_now


def owned(connection, session_id, submission_id):
    concept, session = practice.owned(connection, session_id)
    row = connection.execute(
        "SELECT * FROM practice_submissions WHERE id=? AND session_id=?",
        (submission_id, session_id),
    ).fetchone()
    if not row or row["state"] != "complete":
        raise DomainError("Choose a reviewed practice submission before requesting help.", 409)
    return concept, session, row


def request(database, session_id, submission_id, value):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        concept, session, _ = owned(connection, session_id, submission_id)
        old = connection.execute(
            "SELECT * FROM practice_help WHERE submission_id=? AND client_id=?",
            (submission_id, value.client_id),
        ).fetchone()
        if old:
            if old["requested_level"] != value.level:
                raise DomainError("This help request belongs to another rung.", 409)
            return dict(old)
        practice.require_current(connection, concept, session)
        events = connection.execute(
            "SELECT * FROM practice_help WHERE submission_id=? ORDER BY revision", (submission_id,)
        ).fetchall()
        level = max((r["requested_level"] for r in events if r["state"] == "complete"), default=0)
        if len(events) != value.revision or any(r["state"] != "complete" for r in events):
            raise DomainError(
                "Help changed. Resume the saved request before asking for another rung.", 409
            )
        if value.level not in (0, 4, level + 1) or (level == 4 and value.level > 0):
            raise DomainError(
                "Request the next hint, clarification or explicit worked explanation.", 409
            )
        identifier = uuid4().hex
        connection.execute(
            "INSERT INTO practice_help VALUES (?,?,?,?,?,'preparing',NULL,NULL,NULL,?)",
            (
                identifier,
                submission_id,
                value.client_id,
                value.revision + 1,
                value.level,
                utc_now(),
            ),
        )
        return dict(
            connection.execute("SELECT * FROM practice_help WHERE id=?", (identifier,)).fetchone()
        )


def job_scope(connection, concept_id, payload):
    event = connection.execute(
        "SELECT h.*,s.session_id FROM practice_help h JOIN practice_submissions s ON s.id=h.submission_id WHERE h.id=?",
        (payload.get("event_id"),),
    ).fetchone()
    if not event:
        raise DomainError("Practice help request not found.", 404)
    concept, session, submission = owned(connection, event["session_id"], event["submission_id"])
    if concept["id"] != concept_id:
        raise DomainError("Practice help belongs to a different lesson.", 404)
    if event["state"] != "complete":
        practice.require_current(connection, concept, session)
    return concept, session, submission, event


def enqueue(database, manager, config, session_id, row, *, resume=False):
    if row["state"] == "complete":
        return
    with database.connect() as connection:
        concept, _ = practice.owned(connection, session_id)
    job = manager.enqueue("practice_hint", concept["id"], config, {"event_id": row["id"]})
    with database.connect() as connection:
        connection.execute("UPDATE practice_help SET job_id=? WHERE id=?", (job["id"], row["id"]))
    if resume and job["status"] in {"failed", "interrupted", "cancelled", "blocked", "retrying"}:
        manager.resume(job["id"], config)


async def run_job(job, payload, factory, *, database):
    with database.connect() as connection:
        concept, session, submission, event = job_scope(connection, job["owner_id"], payload)
        if event["state"] == "complete":
            return {"session_id": session["id"], "event_id": event["id"]}
        problem = json.loads(
            connection.execute(
                "SELECT data FROM practice_problems WHERE id=?", (submission["problem_id"],)
            ).fetchone()[0]
        )
        sections, sources, fingerprint = evidence(connection, concept)
        work = json.loads(submission["work"])
        work.pop("drawing", None)
        prior = [
            json.loads(r[0])
            for r in connection.execute(
                "SELECT response FROM practice_help WHERE submission_id=? AND state='complete' ORDER BY revision",
                (submission["id"],),
            )
        ]
        level = event["requested_level"]
        task = {
            "objective": concept["objective"],
            "task": {key: problem[key] for key in ("text", "citations", "kind")},
            "attempt": work,
            "sections": sections,
            "prior_assistance": prior[-8:],
            "requested_level": level,
            "sources": source_context(sources),
        }
        if level == 4:
            task["committed_solution"] = problem["solution"]
    engine = GenerationEngine(database, factory(), concept["id"])
    hint, audit = await assistance.generate_help(
        engine, sources, task, level, private_solution=problem["solution"]
    )
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        concept, session, _, current = job_scope(connection, job["owner_id"], payload)
        if current["state"] == "complete":
            return {"session_id": session["id"], "event_id": event["id"]}
        if evidence(connection, concept)[2] != fingerprint:
            raise DomainError("Practice evidence changed during help preparation.", 409)
        connection.execute(
            "UPDATE practice_help SET state='complete',response=?,verification=? WHERE id=?",
            (
                encode(hint.model_dump()),
                encode(
                    {
                        "audit": audit.model_dump(),
                        "provider": engine.provider_name,
                        "model": engine.model,
                        "schema": 1,
                    }
                ),
                event["id"],
            ),
        )
    return {"session_id": session["id"], "event_id": event["id"]}


def validate_library(connection):
    for row in connection.execute("SELECT * FROM practice_help"):
        if row["state"] not in {"preparing", "complete"}:
            raise ValueError("Invalid practice help state")
        if row["state"] == "complete":
            hint = assistance.Hint.model_validate_json(row["response"])
            audit = assistance.HintAudit.model_validate(json.loads(row["verification"])["audit"])
            if (
                hint.level != row["requested_level"]
                or hint.solution_revealed != (hint.level == 4)
                or not (audit.on_topic and audit.requested_level and audit.no_unrequested_solution)
            ):
                raise ValueError("Invalid practice help delivery")
