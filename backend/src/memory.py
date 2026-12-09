"""Persistent validated generation stages and private diagnostic drafts."""

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.observability import event
from backend.src.work_context import stage


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def course_fingerprint(pages, goal):
    return digest({"pages": pages, "goal": goal.strip()})


class MemoryProvider:
    """Cache only validated output; retain failed drafts separately for diagnosis."""

    def __init__(self, database, provider, owner_id):
        self.database, self.provider, self.owner_id = database, provider, owner_id
        config = getattr(provider, "config", None)
        self.provider_name = getattr(config, "provider", type(provider).__name__)
        self.model = getattr(config, "model", "injected")
        self.endpoint = getattr(config, "base_url", "")

    async def generate(self, system, prompt, output, *, validator=None):
        stage(output.__name__, "checking_cache")
        key = digest(
            {
                "owner": self.owner_id,
                "provider": self.provider_name,
                "model": self.model,
                "endpoint": self.endpoint,
                "system": system,
                "prompt": prompt,
                "schema": output.model_json_schema(),
            }
        )
        with self.database.connect() as connection:
            cached = connection.execute(
                "SELECT * FROM generations WHERE cache_key = ? AND status = 'validated' ORDER BY updated_at DESC LIMIT 1",
                (key,),
            ).fetchone()
        if cached:
            data = json.loads(cached["output"])
            if validator:
                validator(data)
            event(
                "generation.cache_hit",
                generation_id=cached["id"],
                stage=output.__name__,
                owner_id=self.owner_id,
            )
            stage(output.__name__, "reused")
            return output.model_validate(data)
        generation_id = uuid4().hex
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO generations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '[]')",
                (
                    generation_id,
                    key,
                    self.owner_id,
                    output.__name__,
                    self.provider_name,
                    self.model,
                    "running",
                    timestamp(),
                    timestamp(),
                ),
            )
        event(
            "generation.started",
            generation_id=generation_id,
            stage=output.__name__,
            owner_id=self.owner_id,
            provider=self.provider_name,
            model=self.model,
        )
        stage(output.__name__, "generating")

        def record(attempt, status, text, diagnostics):
            # The API key never belongs in the model prompt, but redact it defensively
            # if a provider unexpectedly reflects it in generated text.
            secret = getattr(getattr(self.provider, "config", None), "api_key", "")
            if text and secret:
                text = text.replace(secret, "[REDACTED]")
            with self.database.connect() as connection:
                connection.execute(
                    "INSERT INTO generation_responses (generation_id, attempt, status, output, diagnostics, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (generation_id, attempt, status, text, encode(diagnostics), timestamp()),
                )

        try:
            from backend.src.usage import UsageMeter, current_meter

            usage_token = current_meter.set(
                UsageMeter(self.database, self.owner_id, output.__name__, generation_id)
            )
            try:
                result = await self.provider.generate(
                    system, prompt, output, validator=validator, on_attempt=record
                )
            finally:
                current_meter.reset(usage_token)
        except asyncio.CancelledError:
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE generations SET status='interrupted', updated_at=? WHERE id=?",
                    (timestamp(), generation_id),
                )
            raise
        except Exception as error:
            issues = getattr(error, "issues", [{"type": type(error).__name__}])
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE generations SET status = 'failed', diagnostics = ?, updated_at = ? WHERE id = ?",
                    (encode(issues), timestamp(), generation_id),
                )
            event(
                "generation.failed",
                generation_id=generation_id,
                stage=output.__name__,
                error_type=type(error).__name__,
                issue_types=[issue.get("type") for issue in issues],
                issue_count=len(issues),
            )
            if isinstance(error, DomainError):
                failure = DomainError(
                    f"{error} Generation reference: {generation_id}.", error.status
                )
                failure.issues = issues
                raise failure from None
            raise
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE generations SET status = 'validated', output = ?, updated_at = ? WHERE id = ?",
                (encode(result.model_dump()), timestamp(), generation_id),
            )
        event("generation.validated", generation_id=generation_id, stage=output.__name__)
        stage(output.__name__, "validated")
        return result

    def reject_stage(self, stage):
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE generations SET status = 'rejected', updated_at = ? WHERE owner_id = ? AND stage = ? AND status = 'validated' AND provider = ? AND model = ?",
                (timestamp(), self.owner_id, stage, self.provider_name, self.model),
            )
        event("generation.stage_rejected", owner_id=self.owner_id, stage=stage)
