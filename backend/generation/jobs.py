"""Durable queue execution, checkpoints, cancellation and accounted retry timing."""

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.database import digest, encode
from backend.errors import DomainError
from backend.policy import require_study_access
from backend.runtime import event, generation_job, pause, progress, stream, utc_now

# Persisted task kinds, shared with archive validation.
JOB_KINDS = frozenset(
    {
        "course",
        "lesson",
        "lesson_prefetch",
        "tutor",
        "exam",
        "quality",
        "review",
        "visuals",
        "evaluation",
        "diagnostic",
        "hint",
        "practice_problem",
        "practice_feedback",
        "practice_hint",
        "connections",
    }
)

RETRY_DELAYS = (5, 15, 45, 120, 300)


def read_recovery(connection, identifier):
    row = connection.execute(
        "SELECT data FROM app_state WHERE key=?", (f"job-recovery:{identifier}",)
    ).fetchone()
    return json.loads(row[0]) if row else {}


def recovery_category(error):
    if getattr(error, "recovery", None):
        return error.recovery
    if getattr(error, "issues", None):
        return "content"
    if isinstance(error, DomainError):
        return "provider" if error.status >= 500 else "input"
    return "internal"


def remember_error(connection, job):
    if job["error"]:
        data = read_recovery(connection, job["id"])
        data["last_error"] = job["error"]
        connection.execute(
            "INSERT OR REPLACE INTO app_state VALUES (?,?,?)",
            (f"job-recovery:{job['id']}", encode(data), datetime.now(timezone.utc).isoformat()),
        )


def schedule_retry(connection, job, error, settings, *, current=None):
    current = current or datetime.now(timezone.utc)
    saved = read_recovery(connection, job["id"])
    started = datetime.fromisoformat(saved.get("window_started_at", current.isoformat()))
    if (current - started).total_seconds() >= settings.generation_retry_window_seconds:
        started, saved = current, {}
    count = saved.get("attempts", 0) + 1
    reason = recovery_category(error)
    blocked = reason in {"connection", "balance", "usage", "input", "context"}
    retry_at = None
    if not blocked:
        retry_at = (
            started + timedelta(seconds=settings.generation_retry_window_seconds)
            if count >= settings.generation_retry_limit
            else current + timedelta(seconds=RETRY_DELAYS[min(count - 1, len(RETRY_DELAYS) - 1)])
        ).isoformat()
    messages = {
        "content": "Preparing and checking your material again automatically. You can keep studying.",
        "provider": "The learning service is temporarily unavailable. Your work is saved; we will reconnect automatically.",
        "internal": "Preparation was interrupted. Your work is saved; we will try again automatically.",
        "connection": "Preparation is waiting for a working connection. Check your saved connection in Settings; your work is saved.",
        "balance": "Preparation is waiting for provider credit. Add credit, then continue the saved task.",
        "usage": "Preparation is waiting for your usage allowance. Review Usage and limits, then continue the saved task.",
        "input": "Preparation is waiting for its source material or settings. Your completed work is saved.",
        "context": "This material exceeds the connection's capacity. Your work is saved; check the connection settings before continuing.",
    }
    message = messages.get(reason, messages["internal"])
    if not blocked and count >= settings.generation_retry_limit:
        message = "Preparation is taking longer than usual. Your work is saved. Automatic attempts are resting to limit repeated provider charges; the next retry time is shown below."
    data = {
        "attempts": count,
        "window_started_at": started.isoformat(),
        "retry_at": retry_at,
        "reason": reason,
        "message": message,
        "last_error": str(error) if isinstance(error, DomainError) else type(error).__name__,
        "issues": getattr(error, "issues", []),
    }
    connection.execute(
        "INSERT OR REPLACE INTO app_state VALUES (?,?,?)",
        (f"job-recovery:{job['id']}", encode(data), current.isoformat()),
    )
    connection.execute(
        "UPDATE jobs SET status=?,stage=?,error=?,updated_at=? WHERE id=? AND status='running'",
        (
            "blocked" if blocked else "retrying",
            message,
            message if blocked else None,
            current.isoformat(),
            job["id"],
        ),
    )
    return data


TERMINAL = {"succeeded", "failed", "cancelled", "interrupted", "blocked"}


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


@dataclass(frozen=True)
class JobHandler:
    """Task function and its lifecycle needs, supplied by the application."""

    run: object
    repeat_completed: bool = False
    needs_input: bool = False
    preview: bool = False
    protect_result: bool = True
    on_cancel: object = None
    validate_reuse: object = None


class JobScheduler:
    def __init__(
        self,
        database,
        settings,
        factory,
        *,
        handlers,
        authorize,
        find_pending,
        on_success=None,
        describe=None,
        admit_config=None,
    ):
        self.database, self.settings, self.factory = database, settings, factory
        self.handlers = handlers
        self.authorize = authorize
        self.find_pending = find_pending
        self.on_success = on_success or {}
        self.describe = describe
        self.admit_config = admit_config or (lambda value: value)
        self.runner = None
        self.active = None
        self.active_id = None
        self.previews = {}
        self.stopping = False
        self.issuing_exam = False

    async def start(self):
        with self.database.connect() as connection:
            if self.settings.automatic_generation_recovery:
                connection.execute(
                    "UPDATE jobs SET status='retrying',stage='Continuing saved preparation automatically' WHERE status='interrupted' AND EXISTS (SELECT 1 FROM app_state s WHERE s.key='job-recovery:'||jobs.id AND json_extract(s.data,'$.retry_at') IS NOT NULL)"
                )
                connection.execute(
                    "UPDATE jobs SET status='cancelled',stage='Cancelled' WHERE status='cancelling'"
                )
            connection.execute(
                "UPDATE jobs SET status='interrupted', stage='Interrupted — resume to retry the unfinished stage', updated_at=? WHERE status IN ('running','cancelling')",
                (utc_now(),),
            )
            if self.settings.automatic_generation_recovery:
                connection.execute(
                    "UPDATE jobs SET status='queued',stage='Continuing saved preparation automatically',updated_at=? WHERE status='interrupted' AND payload != '{}'",
                    (utc_now(),),
                )
        self.runner = asyncio.create_task(self._loop())

    async def close(self):
        self.stopping = True
        tasks = [task for task in (self.runner, self.active) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def enqueue(self, kind, owner, config, payload):
        clean_config = {
            key: config[key]
            for key in ("provider", "model", "base_url", "role_routes", "route_revision")
            if key in config
        }
        clean_config = self.admit_config(clean_config)
        key_payload = {key: value for key, value in payload.items() if key != "filename"}
        key = digest({"kind": kind, "owner": owner, "config": clean_config, "input": key_payload})
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_study_access(connection)
            self.authorize(connection, kind, owner, payload)
            pending = self.find_pending(connection, kind, owner, payload)
            if pending:
                return self.get(pending)
            existing = connection.execute(
                "SELECT id FROM jobs WHERE dedup_key=? AND status != 'cancelled' AND (?=0 OR status != 'succeeded') ORDER BY created_at DESC LIMIT 1",
                (key, int(self.handlers[kind].repeat_completed)),
            ).fetchone()
            if existing:
                callback = self.handlers[kind].validate_reuse
                if callback:
                    callback(connection, existing)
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
                    utc_now(),
                    utc_now(),
                ),
            )
        event("job.queued", job_id=identifier, kind=kind)
        return self.get(identifier)

    def get(self, identifier):
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Generation job not found.", 404)
            if self.handlers[row["kind"]].protect_result:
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
        config = json.loads(row["config"])
        result["route_revision"] = config.get("route_revision", 0)
        result["routes"] = [
            {
                "role": role,
                "role_revision": value["revision"],
                "inherited": value["inherit"],
                **(
                    {key: config.get(key, "") for key in ("provider", "model", "base_url")}
                    if value["inherit"]
                    else value["connection"]
                ),
            }
            for role, value in config.get("role_routes", {}).items()
        ]
        result["result"] = json.loads(row["result"]) if row["result"] else None
        if self.describe:
            with self.database.connect() as connection:
                self.describe(connection, row, result)
        with self.database.connect() as connection:
            recovery = read_recovery(connection, identifier)
        result["recovery"] = {
            key: recovery[key] for key in ("attempts", "retry_at", "reason") if key in recovery
        }
        result["provisional_text"] = self.previews.get(identifier, "")
        return result

    def diagnostics(self, identifier):
        self.get(identifier)  # Keep the active-test access boundary.
        with self.database.connect() as connection:
            recovery = read_recovery(connection, identifier)
            if not recovery:
                row = connection.execute(
                    "SELECT error FROM jobs WHERE id=?", (identifier,)
                ).fetchone()
                return {"last_error": row[0]} if row and row[0] else {}
            return recovery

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
                (status, status.title(), utc_now(), identifier),
            )
        if self.active_id == identifier and self.active:
            self.active.cancel()
            await asyncio.gather(self.active, return_exceptions=True)
        self.previews.pop(identifier, None)
        return self.get(identifier)

    def resume(self, identifier, config=None, *, use_current=False):
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            require_study_access(connection)
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise DomainError("Job not found.", 404)
            if row["status"] not in {"failed", "interrupted", "cancelled", "blocked", "retrying"}:
                raise DomainError("Only stopped jobs can be resumed.", 409)
            if self.handlers[row["kind"]].needs_input and not json.loads(row["payload"]):
                raise DomainError("This job no longer has resumable input.", 409)
            if connection.execute(
                "SELECT 1 FROM jobs WHERE dedup_key=? AND id != ? AND status IN ('queued','running','cancelling','retrying')",
                (row["dedup_key"], identifier),
            ).fetchone():
                raise DomainError("An equivalent job is already active. Open it instead.", 409)
            if config is not None and use_current:
                replacement = self.admit_config(config)
                replacement["route_revision"] = (
                    json.loads(row["config"]).get("route_revision", 0) + 1
                )
                key = digest(
                    {
                        "kind": row["kind"],
                        "owner": row["owner_id"],
                        "config": replacement,
                        "input": {
                            key: value
                            for key, value in json.loads(row["payload"]).items()
                            if key != "filename"
                        },
                    }
                )
                connection.execute(
                    "UPDATE jobs SET config=?,dedup_key=? WHERE id=?",
                    (
                        encode(replacement),
                        key,
                        identifier,
                    ),
                )
            remember_error(connection, row)
            connection.execute(
                "UPDATE jobs SET status='queued', stage='Queued to resume', error=NULL, updated_at=? WHERE id=?",
                (utc_now(), identifier),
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
                        if test or self.issuing_exam
                        else connection.execute(
                            "SELECT j.* FROM jobs j LEFT JOIN app_state s ON s.key='job-recovery:'||j.id WHERE j.status='queued' OR (j.status='retrying' AND json_extract(s.data,'$.retry_at')<=?) ORDER BY CASE WHEN COALESCE(json_extract(j.payload,'$.background'),0)=0 THEN 0 WHEN j.kind='exam' THEN 1 WHEN json_extract(j.payload,'$.ahead')=1 THEN 3 ELSE 2 END, j.created_at LIMIT 1",
                            (utc_now(),),
                        ).fetchone()
                    )
                    if row:
                        connection.execute(
                            "UPDATE jobs SET status='running', stage='Starting', updated_at=? WHERE id=?",
                            (utc_now(), row["id"]),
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
                if not row or row["status"] != "running":
                    raise asyncio.CancelledError()
                connection.execute(
                    "UPDATE jobs SET stage=?, updated_at=? WHERE id=?",
                    (f"{name}: {status}", utc_now(), identifier),
                )

        async def wait_for_study():
            while True:
                with self.database.connect() as connection:
                    active_test = connection.execute(
                        "SELECT 1 FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL LIMIT 1"
                    ).fetchone()
                if not self.issuing_exam and not active_test:
                    return
                await asyncio.sleep(0.1)

        pause_token = pause.set(wait_for_study)
        job_token = generation_job.set(identifier)
        token = progress.set(report)
        stream_token = stream.set(
            (lambda raw: self.previews.__setitem__(identifier, text_preview(raw)))
            if self.handlers[job["kind"]].preview
            else None
        )
        try:
            payload = json.loads(job["payload"])
            config = json.loads(job["config"])

            def factory():
                return self.factory(config)

            handler = self.handlers[job["kind"]].run
            result = await handler(job, payload, factory)
            with self.database.connect() as connection:
                # Successful jobs need no raw upload/request retention to be resumed.
                connection.execute(
                    "UPDATE jobs SET status='succeeded', stage='Complete', result=?, payload='{}', updated_at=? WHERE id=?",
                    (encode(result), utc_now(), identifier),
                )
                connection.execute(
                    "DELETE FROM app_state WHERE key=?", (f"job-recovery:{identifier}",)
                )
            event("job.completed", job_id=identifier)
            callback = self.on_success.get(job["kind"])
            if callback:
                callback(job, payload, config, result)
        except asyncio.CancelledError:
            status = "interrupted" if self.stopping else "cancelled"
            with self.database.connect() as connection:
                current = connection.execute(
                    "SELECT status FROM jobs WHERE id=?", (identifier,)
                ).fetchone()
                if current and current[0] in {"cancelling", "cancelled"}:
                    status = "cancelled"
                connection.execute(
                    "UPDATE jobs SET status=?, stage=?, updated_at=? WHERE id=?",
                    (status, status.title(), utc_now(), identifier),
                )
                callback = self.handlers[job["kind"]].on_cancel
                if callback:
                    callback(connection, job)
        except Exception as error:
            if self.settings.automatic_generation_recovery:
                with self.database.connect() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    # Respect cancellation even when it races with a provider response.
                    current = connection.execute(
                        "SELECT status FROM jobs WHERE id=?", (identifier,)
                    ).fetchone()
                    if current and current[0] == "cancelling":
                        connection.execute(
                            "UPDATE jobs SET status='cancelled',stage='Cancelled',updated_at=? WHERE id=?",
                            (utc_now(), identifier),
                        )
                    if current and current[0] == "running":
                        recovery = schedule_retry(connection, job, error, self.settings)
                        event(
                            "job.recovery_scheduled",
                            job_id=identifier,
                            reason=recovery["reason"],
                            attempts=recovery["attempts"],
                            retry_at=recovery["retry_at"],
                        )
                return
            message = (
                str(error)
                if isinstance(error, DomainError)
                else "Generation failed. Check the development log for this job reference."
            )
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE jobs SET status='failed', stage='Needs attention', error=?, updated_at=? WHERE id=?",
                    (message, utc_now(), identifier),
                )
            event("job.failed", job_id=identifier, error_type=type(error).__name__)
        finally:
            pause.reset(pause_token)
            generation_job.reset(job_token)
            progress.reset(token)
            stream.reset(stream_token)
            self.previews.pop(identifier, None)


def delete_course_state(connection, course_id):
    """Remove this module's saved state before the course is deleted, in the same transaction."""
    connection.execute(
        "DELETE FROM app_state WHERE key IN (SELECT 'job-recovery:'||id FROM jobs WHERE owner_id=? OR owner_id IN (SELECT id FROM concepts WHERE course_id=?) OR json_extract(result,'$.course_id')=? OR owner_id IN (SELECT id FROM content_reports WHERE concept_id IN (SELECT id FROM concepts WHERE course_id=?)))",
        (course_id, course_id, course_id, course_id),
    )
    connection.execute(
        "DELETE FROM jobs WHERE owner_id=? OR owner_id IN (SELECT id FROM concepts WHERE course_id=?) OR json_extract(result, '$.course_id')=?",
        (course_id, course_id, course_id),
    )
    connection.execute(
        "DELETE FROM jobs WHERE owner_id IN (SELECT id FROM content_reports WHERE concept_id IN (SELECT id FROM concepts WHERE course_id=?))",
        (course_id,),
    )
