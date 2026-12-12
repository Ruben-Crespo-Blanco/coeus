"""Application-owned model roles and non-secret, immutable admission snapshots."""

import json
from typing import Literal

from pydantic import Field

from backend.database import encode
from backend.errors import DomainError
from backend.generation.providers import HTTPProvider, ProviderConfig
from backend.policy import require_study_access
from backend.schemas import StrictModel

ROLES = {
    "planning": "Course planning",
    "tutoring": "Teaching, diagnostics and feedback",
    "authoring": "Questions and open problems",
    "checking": "Independent checking",
    "visuals": "Visual explanations",
}
STAGE_ROLES = {
    "CoursePlan": "planning",
    "PlanningOrder": "planning",
    "Teaching": "tutoring",
    "TutorReply": "tutoring",
    "TutorTurn": "tutoring",
    "DiagnosticStep": "tutoring",
    "DiagnosticSummary": "tutoring",
    "Hint": "tutoring",
    "PracticeFeedback": "tutoring",
    "ConnectionProposal": "tutoring",
    "QuestionBank": "authoring",
    "QuestionReplacements": "authoring",
    "EvaluationBank": "authoring",
    "PracticeProblem": "authoring",
    "AssessmentAudit": "checking",
    "FreshTestAudit": "checking",
    "VariantAudit": "checking",
    "ItemCheck": "checking",
    "ContentCheck": "checking",
    "ConnectionAudit": "checking",
    "HintAudit": "checking",
    "PracticeProblemAudit": "checking",
    "VisualAudit": "checking",
    "VisualPlan": "visuals",
}


class Connection(StrictModel):
    provider: Literal["openai", "deepseek", "anthropic", "compatible"]
    model: str = Field(min_length=1, max_length=200)
    base_url: str = Field(default="", max_length=2000)


class RoleChoice(StrictModel):
    inherit: bool = True
    revision: int = Field(default=0, ge=0)
    connection: Connection | None = None
    api_key: str = Field(default="", max_length=4000, repr=False)


def checked_connection(value):
    value = Connection.model_validate(value)
    if value.provider != "compatible" and value.base_url:
        raise DomainError("Only compatible routes accept a custom base URL.")
    # Validate selection/URL without contacting a model or requiring a stored key.
    HTTPProvider(ProviderConfig(**value.model_dump(), api_key="route-validation-only"))
    return value.model_dump()


def settings(connection):
    saved = {
        row["role"]: {**json.loads(row["data"]), "revision": row["revision"]}
        for row in connection.execute("SELECT * FROM model_role_settings")
    }
    return {
        role: saved.get(role, {"inherit": True, "connection": None, "revision": 0})
        for role in ROLES
    }


def read(database, base):
    with database.connect() as connection:
        require_study_access(connection)
        saved = settings(connection)
        return {
            "roles": [
                {
                    "role": role,
                    "title": title,
                    **value,
                    "effective": base if value["inherit"] else value["connection"],
                }
                for role, title in ROLES.items()
                for value in [saved[role]]
            ],
            "notice": "Inherit uses the connection selected when work starts. Saved jobs retain their admitted routes; no automatic fallback or model probing.",
        }


def save(database, credentials, role, value):
    if role not in ROLES:
        raise DomainError("Unknown model role.", 404)
    if not value.inherit and not value.connection:
        raise DomainError("Choose a connection or inherit the main selection.")
    target = checked_connection(value.connection) if not value.inherit else None
    if value.api_key and not target:
        raise DomainError("Save a role key only with an explicit target connection.")
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_study_access(connection)
        old = settings(connection)[role]
        if old["revision"] != value.revision:
            raise DomainError("This role changed in another view. Reload before saving.", 409)
        if value.api_key:
            credentials.save(target["provider"], target["base_url"], value.api_key)
        data = {"inherit": value.inherit, "connection": target}
        connection.execute(
            "INSERT INTO model_role_settings VALUES (?,?,?) ON CONFLICT(role) DO UPDATE SET revision=excluded.revision,data=excluded.data",
            (role, value.revision + 1, encode(data)),
        )
    return {**data, "revision": value.revision + 1}


def validate_snapshot(config):
    if set(config) - {"provider", "model", "base_url", "role_routes", "route_revision"}:
        raise ValueError("Unsupported route snapshot fields")
    if type(config.get("route_revision", 0)) is not int or config.get("route_revision", 0) < 0:
        raise ValueError("Invalid route revision")
    routes = config.get("role_routes", {})
    if not isinstance(routes, dict) or set(routes) - ROLES.keys():
        raise ValueError("Unknown snapshot roles")
    for saved in routes.values():
        if not isinstance(saved, dict) or set(saved) != {"inherit", "connection", "revision"}:
            raise ValueError("Invalid role snapshot")
        value = RoleChoice.model_validate(saved)
        if not value.inherit:
            if not value.connection:
                raise ValueError("An overridden route needs a connection")
            checked_connection(value.connection)


def snapshot(database, base):
    if "role_routes" in base:
        validate_snapshot(base)
        return base
    with database.connect() as connection:
        routes = settings(connection)
    result = {
        **{key: base[key] for key in ("provider", "model", "base_url") if key in base},
        "role_routes": routes,
        "route_revision": 0,
    }
    validate_snapshot(result)
    return result


class RoutedProvider:
    """Resolve one explicit stage role; transport/credentials stay in the injected factory."""

    def __init__(self, config, factory):
        validate_snapshot(config)
        self.snapshot, self.factory = config, factory

    def route(self, stage):
        role = STAGE_ROLES.get(stage)
        if not role:
            raise DomainError(f"No model role is registered for generation stage {stage}.", 409)
        choice = self.snapshot.get("role_routes", {}).get(
            role, {"inherit": True, "connection": None, "revision": 0}
        )
        target = (
            {
                key: self.snapshot[key]
                for key in ("provider", "model", "base_url")
                if key in self.snapshot
            }
            if choice["inherit"]
            else choice["connection"]
        )
        return dict(target), {
            "role": role,
            "role_revision": choice["revision"],
            "route_revision": self.snapshot.get("route_revision", 0),
            "inherited": choice["inherit"],
        }

    def identity(self, stage=None):
        target, _ = (
            self.route(stage)
            if stage
            else (
                {
                    key: self.snapshot[key]
                    for key in ("provider", "model", "base_url")
                    if key in self.snapshot
                },
                {},
            )
        )
        if target.get("provider"):
            return {
                "provider": target["provider"],
                "model": target.get("model", ""),
                "endpoint": target.get("base_url", ""),
            }
        provider = self.factory(target)
        config = getattr(provider, "config", None)
        return {
            "provider": getattr(config, "provider", type(provider).__name__),
            "model": getattr(config, "model", "injected"),
            "endpoint": getattr(config, "base_url", ""),
        }

    def for_stage(self, stage):
        target, metadata = self.route(stage)
        try:
            provider = self.factory(target)
        except DomainError as error:
            raise DomainError(
                f"The {ROLES[metadata['role']]} route is unavailable: {error}",
                error.status,
                recovery="credentials",
            ) from None
        return provider, metadata
