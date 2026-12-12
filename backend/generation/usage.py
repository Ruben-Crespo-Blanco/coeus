"""Provider accounting, estimated spending and local generation allowances."""

import json
import math
from contextvars import ContextVar
from uuid import uuid4

from pydantic import Field, model_validator

from backend.database import encode
from backend.errors import DomainError
from backend.policy import require_study_access
from backend.runtime import utc_now
from backend.schemas import StrictModel

current_meter = ContextVar("provider_usage_meter", default=None)


output_budget = ContextVar("provider_output_budget", default=None)


class UsageSettings(StrictModel):
    token_limit: int | None = Field(default=None, ge=1)
    spend_limit: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    input_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    output_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    price_note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def known_prices(self):
        if self.spend_limit is not None and (self.input_price is None or self.output_price is None):
            raise ValueError(
                "A spending limit requires configured input and output prices per million tokens."
            )
        return self


class ConnectionProbe(StrictModel):
    text: str


def scope_for(config):
    import hashlib

    return hashlib.sha256(
        encode([config.provider, config.model, config.base_url.rstrip("/")]).encode()
    ).hexdigest()


def preferences(connection, scope):
    row = connection.execute("SELECT data FROM usage_settings WHERE scope=?", (scope,)).fetchone()
    return json.loads(row[0]) if row else {**UsageSettings().model_dump(), "period_started_at": ""}


def save_settings(database, config, value, reset=False):

    scope = scope_for(config)
    with database.connect() as connection:
        require_study_access(connection)
        previous = preferences(connection, scope)
        if (
            not reset
            and value.currency != previous["currency"]
            and connection.execute(
                "SELECT 1 FROM usage_events WHERE scope=? AND created_at>=? LIMIT 1",
                (scope, previous["period_started_at"]),
            ).fetchone()
        ):
            raise DomainError(
                "Start a new accounting period to change currency. Historical cost estimates retain their original currency.",
                409,
            )
        data = {
            **value.model_dump(),
            "period_started_at": utc_now() if reset else previous["period_started_at"],
        }
        connection.execute(
            "INSERT INTO usage_settings VALUES (?, ?) ON CONFLICT(scope) DO UPDATE SET data=excluded.data",
            (scope, encode(data)),
        )
    return data


def totals(connection, scope, since="", course_id=None, currency=None):
    rows = connection.execute(
        "SELECT * FROM usage_events WHERE scope=? AND created_at>=? AND (? IS NULL OR course_id=?)",
        (scope, since, course_id, course_id),
    ).fetchall()
    return {
        "requests": len(rows),
        "input_tokens": sum(r["input_tokens"] or 0 for r in rows),
        "output_tokens": sum(r["output_tokens"] or 0 for r in rows),
        "unknown_usage_requests": sum(
            r["input_tokens"] is None or r["output_tokens"] is None for r in rows
        ),
        "estimated_cost": sum(r["cost"] or 0 for r in rows)
        if rows
        and all(r["cost"] is not None for r in rows)
        and len({r["currency"] for r in rows}) == 1
        and (currency is None or rows[0]["currency"] == currency)
        else 0
        if not rows
        else None,
    }


def summary(database, config, course_id=None):

    scope = scope_for(config)
    with database.connect() as connection:
        require_study_access(connection)
        prefs = preferences(connection, scope)
        records = [
            dict(r)
            for r in connection.execute(
                "SELECT id, operation, status, input_tokens, output_tokens, cost, currency, course_id, created_at FROM usage_events WHERE scope=? AND (? IS NULL OR course_id=?) ORDER BY created_at DESC LIMIT 50",
                (scope, course_id, course_id),
            )
        ]
        return {
            "provider": config.provider,
            "model": config.model,
            "settings": prefs,
            "period": totals(
                connection, scope, prefs["period_started_at"], currency=prefs["currency"]
            ),
            "course": totals(connection, scope, course_id=course_id, currency=prefs["currency"])
            if course_id
            else None,
            "records": records,
            "notice": "Reported token usage and configured cost estimates; missing usage or prices remain unknown. In-flight requests can exceed a local limit. Resetting the accounting period preserves history. Prices do not include automatic cache discounts or other billing adjustments.",
        }


class UsageMeter:
    def __init__(self, database, owner, operation, generation=None):
        self.database, self.owner, self.operation, self.generation = (
            database,
            owner,
            operation,
            generation,
        )

    def begin(self, config):

        scope, identifier = scope_for(config), uuid4().hex
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            prefs = preferences(connection, scope)
            used = totals(connection, scope, prefs["period_started_at"], currency=prefs["currency"])
            capped = prefs["token_limit"] is not None or prefs["spend_limit"] is not None
            if capped and used["unknown_usage_requests"]:
                raise DomainError(
                    "Usage is unknown or a request is still in flight. Review usage before another capped request; no additional provider call was made.",
                    409,
                    recovery="usage",
                )
            if (
                prefs["token_limit"] is not None
                and used["input_tokens"] + used["output_tokens"] >= prefs["token_limit"]
            ):
                raise DomainError(
                    "The configured token limit was reached. Review usage or change the limit before continuing.",
                    409,
                    recovery="usage",
                )
            if prefs["spend_limit"] is not None and (
                used["estimated_cost"] is None or used["estimated_cost"] >= prefs["spend_limit"]
            ):
                raise DomainError(
                    "The configured estimated spending limit was reached. No additional provider call was made.",
                    409,
                    recovery="usage",
                )
            course = connection.execute(
                "SELECT course_id FROM concepts WHERE id=? UNION SELECT id FROM courses WHERE id=?",
                (self.owner, self.owner),
            ).fetchone()
            connection.execute(
                "INSERT INTO usage_events (id, scope, provider, model, owner_id, course_id, operation, generation_id, status, input_tokens, output_tokens, cost, currency, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'in_flight', NULL, NULL, NULL, ?, ?)",
                (
                    identifier,
                    scope,
                    config.provider,
                    config.model,
                    self.owner,
                    course[0] if course else self.owner,
                    self.operation,
                    self.generation,
                    prefs["currency"],
                    utc_now(),
                ),
            )
        return identifier, prefs

    def finish(self, ticket, usage=None):
        identifier, prefs = ticket
        usage = usage if isinstance(usage, dict) else {}

        def count(*names):
            value = next((usage[n] for n in names if n in usage), None)
            return value if type(value) is int and 0 <= value <= 9_000_000_000_000 else None

        incoming, outgoing = (
            count("prompt_tokens", "input_tokens"),
            count("completion_tokens", "output_tokens"),
        )
        if incoming is not None:
            for name in ("cache_read_input_tokens", "cache_creation_input_tokens"):
                if type(usage.get(name)) is int and usage[name] >= 0:
                    incoming += usage[name]
        known = incoming is not None and outgoing is not None
        cost = (
            (incoming * prefs["input_price"] + outgoing * prefs["output_price"]) / 1_000_000
            if known and prefs["input_price"] is not None and prefs["output_price"] is not None
            else None
        )
        if cost is not None and not math.isfinite(cost):
            cost = None
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE usage_events SET status=?, input_tokens=?, output_tokens=?, cost=? WHERE id=? AND status='in_flight'",
                ("reported" if known else "unknown", incoming, outgoing, cost, identifier),
            )


def recover_unknown_usage(connection):
    connection.execute("UPDATE usage_events SET status='unknown' WHERE status='in_flight'")
