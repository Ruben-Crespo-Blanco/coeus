"""Single-worker durable local jobs, cooperative cancellation, and safe tutor previews."""

import asyncio
import base64
import json
from uuid import uuid4

from backend.src import assessment, corrections, curriculum, evaluation, imports, tutor, visuals
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.memory import digest, timestamp
from backend.src.observability import event
from backend.src.pedagogy import require_study_access
from backend.src.work_context import progress, stream

TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}


def text_preview(raw):
    """Extract only the root JSON 'text' string, never keys or nested diagnostics."""
    depth, index = 0, 0
    while index < len(raw):
        char = raw[index]
        if char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        elif char == '"':
            start = index
            index += 1
            escaped = False
            while index < len(raw):
                if raw[index] == '"' and not escaped:
                    break
                if raw[index] == "\\" and not escaped:
                    escaped = True
                else:
                    escaped = False
                index += 1
            if depth == 1 and raw[start : index + 1] == '"text"':
                tail = raw[index + 1 :].lstrip()
                if not tail.startswith(":"):
                    return ""
                tail = tail[1:].lstrip()
                if not tail.startswith('"'):
                    return ""
                try:
                    return json.JSONDecoder().raw_decode(tail)[0]
                except json.JSONDecodeError:
                    # Incomplete escaped characters stay hidden until complete.
                    for trim in range(min(12, len(tail) - 1) + 1):
                        try:
                            return json.loads((tail[:-trim] if trim else tail) + '"')
                        except json.JSONDecodeError:
                            pass
                    return ""
        index += 1
    return ""


class JobManager:
    def __init__(self, database, settings, factory, research):
        self.database, self.settings, self.factory, self.research = (
            database,
            settings,
            factory,
            research,
        )
        self.runner = None
        self.active = None
        self.active_id = None
        self.previews = {}
        self.stopping = False

    async def start(self):
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE jobs SET status='interrupted', stage='Interrupted — resume to retry the unfinished stage', updated_at=? WHERE status IN ('running','cancelling')",
                (timestamp(),),
            )
            connection.execute("UPDATE generations SET status='interrupted' WHERE status='running'")
            connection.execute("UPDATE usage_events SET status='unknown' WHERE status='in_flight'")
        self.runner = asyncio.create_task(self._loop())

    async def close(self):
        self.stopping = True
        tasks = [task for task in (self.runner, self.active) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def enqueue(self, kind, owner, config, payload):
        clean_config = {
            key: config[key] for key in ("provider", "model", "base_url") if key in config
        }
        key_payload = {key: value for key, value in payload.items() if key != "filename"}
        key = digest({"kind": kind, "owner": owner, "config": clean_config, "input": key_payload})
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_study_access(connection)
            if kind in {"lesson", "tutor", "quality", "visuals", "evaluation"}:
                concept = curriculum.get_concept(connection, owner)
                curriculum.require_unlocked(connection, concept)
            if kind == "review":
                report = connection.execute(
                    "SELECT concept_id FROM content_reports WHERE id=?", (owner,)
                ).fetchone()
                if not report:
                    raise DomainError("Report not found.", 404)
                curriculum.require_unlocked(
                    connection, curriculum.get_concept(connection, report[0])
                )
            existing = connection.execute(
                "SELECT id FROM jobs WHERE dedup_key=? AND status != 'cancelled' AND (? != 'lesson' OR status != 'succeeded') ORDER BY created_at DESC LIMIT 1",
                (key, kind),
            ).fetchone()
            if existing:
                if kind == "course":
                    saved = connection.execute(
                        "SELECT c.deleted_at FROM jobs j JOIN courses c ON c.id=json_extract(j.result, '$.course_id') WHERE j.id=?",
                        (existing["id"],),
                    ).fetchone()
                    if saved and saved["deleted_at"]:
                        raise DomainError("This course is in Trash. Restore it to continue.", 409)
                return self.get(existing["id"])
            identifier = uuid4().hex
            connection.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, 'queued', 'Queued', NULL, NULL, ?, ?)",
                (
                    identifier,
                    key,
                    kind,
                    owner,
                    encode(clean_config),
                    encode(payload),
                    timestamp(),
                    timestamp(),
                ),
            )
        event("job.queued", job_id=identifier, kind=kind)
        return self.get(identifier)

    def get(self, identifier):
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Generation job not found.", 404)
            if row["kind"] in {"tutor", "quality", "review", "visuals", "evaluation"}:
                require_study_access(connection)
        result = {
            key: row[key]
            for key in (
                "id",
                "kind",
                "owner_id",
                "status",
                "stage",
                "created_at",
                "updated_at",
                "error",
            )
        }
        result["provider"] = json.loads(row["config"]).get("provider", "injected")
        result["model"] = json.loads(row["config"]).get("model", "injected")
        result["result"] = json.loads(row["result"]) if row["result"] else None
        result["provisional_text"] = self.previews.get(identifier, "")
        return result

    def list(self):
        with self.database.connect() as connection:
            require_study_access(connection)
            identifiers = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM jobs ORDER BY created_at DESC LIMIT 40"
                )
            ]
        return [self.get(identifier) for identifier in identifiers]

    async def cancel(self, identifier):
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM jobs WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Job not found.", 404)
            if row["status"] == "succeeded":
                raise DomainError("This job already completed.", 409)
            status = "cancelling" if row["status"] == "running" else "cancelled"
            connection.execute(
                "UPDATE jobs SET status=?, stage=?, updated_at=? WHERE id=?",
                (status, status.title(), timestamp(), identifier),
            )
        if self.active_id == identifier and self.active:
            self.active.cancel()
            await asyncio.gather(self.active, return_exceptions=True)
        self.previews.pop(identifier, None)
        return self.get(identifier)

    def resume(self, identifier):
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_study_access(connection)
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Job not found.", 404)
            if row["status"] not in {"failed", "interrupted", "cancelled"}:
                raise DomainError("Only stopped jobs can be resumed.", 409)
            if row["kind"] in {"course", "tutor"} and not json.loads(row["payload"]):
                raise DomainError("This job no longer has resumable input.", 409)
            if connection.execute(
                "SELECT 1 FROM jobs WHERE dedup_key=? AND id != ? AND status IN ('queued','running','cancelling')",
                (row["dedup_key"], identifier),
            ).fetchone():
                raise DomainError("An equivalent job is already active. Open it instead.", 409)
            connection.execute(
                "UPDATE jobs SET status='queued', stage='Queued to resume', error=NULL, updated_at=? WHERE id=?",
                (timestamp(), identifier),
            )
        return self.get(identifier)

    async def _loop(self):
        while True:
            if not self.active or self.active.done():
                with self.database.connect() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    # Restored active tests keep their study boundary while jobs wait.
                    test = connection.execute(
                        "SELECT 1 FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL LIMIT 1"
                    ).fetchone()
                    row = (
                        None
                        if test
                        else connection.execute(
                            "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1"
                        ).fetchone()
                    )
                    if row:
                        connection.execute(
                            "UPDATE jobs SET status='running', stage='Starting', updated_at=? WHERE id=?",
                            (timestamp(), row["id"]),
                        )
                if row:
                    self.active_id = row["id"]
                    self.active = asyncio.create_task(self._run(dict(row)))
            await asyncio.sleep(0.1)

    async def _run(self, job):
        identifier = job["id"]

        def report(name, status):
            with self.database.connect() as connection:
                row = connection.execute(
                    "SELECT status FROM jobs WHERE id=?", (identifier,)
                ).fetchone()
                if not row or row["status"] == "cancelling":
                    raise asyncio.CancelledError()
                connection.execute(
                    "UPDATE jobs SET stage=?, updated_at=? WHERE id=?",
                    (f"{name}: {status}", timestamp(), identifier),
                )

        token = progress.set(report)
        stream_token = stream.set(
            (lambda raw: self.previews.__setitem__(identifier, text_preview(raw)))
            if job["kind"] == "tutor"
            else None
        )
        try:
            payload = json.loads(job["payload"])
            config = json.loads(job["config"])

            def factory():
                return self.factory(config)

            if job["kind"] == "course":
                if payload.get("files"):
                    course_id = await imports.create(
                        self.database,
                        self.settings,
                        factory,
                        payload["files"],
                        payload["goal"],
                        payload.get("retain_pdf", False),
                        payload.get("source_policy", "supplement"),
                    )
                else:
                    course_id = await curriculum.create_course(
                        self.database,
                        self.settings,
                        factory,
                        base64.b64decode(payload["pdf"], validate=True),
                        payload["filename"],
                        payload["goal"],
                        payload.get("retain_pdf", False),
                        payload.get("source_policy", "supplement"),
                    )
                result = {"course_id": course_id}
            elif job["kind"] == "lesson":
                await curriculum.open_lesson(
                    self.database, self.settings, factory, self.research, job["owner_id"]
                )
                with self.database.connect() as connection:
                    concept = curriculum.get_concept(connection, job["owner_id"])
                    result = {"course_id": concept["course_id"], "concept_id": concept["id"]}
            elif job["kind"] == "tutor":
                result = await tutor.reply(
                    self.database,
                    factory,
                    job["owner_id"],
                    payload["text"],
                    payload["client_id"],
                    payload.get("mode", "auto"),
                )
            elif job["kind"] == "quality":
                result = await assessment.prepare_alternatives(
                    self.database, factory, job["owner_id"]
                )
            elif job["kind"] == "visuals":
                result = await visuals.generate(self.database, factory, job["owner_id"])
            elif job["kind"] == "evaluation":
                result = await evaluation.generate(
                    self.database, factory, job["owner_id"], payload.get("delay_days", 3)
                )
            else:
                result = await corrections.review_report(self.database, factory, job["owner_id"])
            with self.database.connect() as connection:
                # Successful jobs need no raw upload/request retention to be resumed.
                connection.execute(
                    "UPDATE jobs SET status='succeeded', stage='Complete', result=?, payload='{}', updated_at=? WHERE id=?",
                    (encode(result), timestamp(), identifier),
                )
            event("job.completed", job_id=identifier)
        except asyncio.CancelledError:
            status = "interrupted" if self.stopping else "cancelled"
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE jobs SET status=?, stage=?, updated_at=? WHERE id=?",
                    (status, status.title(), timestamp(), identifier),
                )
                if job["kind"] == "tutor":
                    payload = json.loads(job["payload"])
                    connection.execute(
                        "UPDATE messages SET status='failed' WHERE concept_id=? AND client_id=? AND status='pending'",
                        (job["owner_id"], payload["client_id"]),
                    )
        except Exception as error:
            message = (
                str(error)
                if isinstance(error, DomainError)
                else "Generation failed. Check the development log for this job reference."
            )
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE jobs SET status='failed', stage='Needs attention', error=?, updated_at=? WHERE id=?",
                    (message, timestamp(), identifier),
                )
            event("job.failed", job_id=identifier, error_type=type(error).__name__)
        finally:
            progress.reset(token)
            stream.reset(stream_token)
            self.previews.pop(identifier, None)
