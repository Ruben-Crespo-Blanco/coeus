"""Provider credentials, connection checks and usage settings endpoints."""

import os
from dataclasses import replace

from fastapi import APIRouter, Request

import backend.generation.usage as generation_usage
from backend.api.http import provider_selection
from backend.errors import ContentValidationError, DomainError
from backend.generation.providers import (
    MODEL_SUGGESTIONS,
    HTTPProvider,
    public_preferences,
    resolve_provider,
)
from backend.policy import require_study_access
from backend.schemas import ProviderPreferences

router = APIRouter()


@router.get("/api/providers/{provider}/settings")
def provider_settings(request: Request, provider: str):
    database = request.app.state.database
    credentials = request.app.state.credentials
    return public_preferences(database, credentials, provider)


@router.put("/api/providers/{provider}/settings")
def save_provider(request: Request, provider: str, preferences: ProviderPreferences):
    database = request.app.state.database
    credentials = request.app.state.credentials
    headers = {
        "x-ai-provider": provider,
        "x-ai-model": preferences.model,
        "x-ai-base-url": preferences.base_url,
    }
    if preferences.api_key:
        headers["x-ai-key"] = preferences.api_key
    resolve_provider(database, credentials, headers)
    return public_preferences(database, credentials, provider)


@router.delete("/api/providers/{provider}/key", status_code=204)
def remove_provider_key(request: Request, provider: str):
    database = request.app.state.database
    credentials = request.app.state.credentials
    preferences = public_preferences(database, credentials, provider)
    credentials.delete(provider, preferences["base_url"])


@router.get("/api/config")
def config(request: Request):
    database = request.app.state.database
    settings = request.app.state.settings
    with database.connect() as connection:
        latest = connection.execute(
            "SELECT provider, model FROM provider_settings ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
    return {
        "provider": latest["provider"] if latest else os.getenv("COEUS_PROVIDER", "openai"),
        "model": latest["model"] if latest else os.getenv("COEUS_MODEL", ""),
        "model_suggestions": MODEL_SUGGESTIONS,
        "mastery_threshold": settings.mastery_threshold,
        "review_days": settings.review_days,
        "external_research": settings.external_research,
    }


@router.get("/api/providers/models")
async def provider_models(request: Request):
    database = request.app.state.database
    credentials = request.app.state.credentials
    config = resolve_provider(database, credentials, request.headers)
    provider = HTTPProvider(replace(config, model=config.model or "model-discovery"))
    return {"models": await provider.list_models()}


@router.get("/api/usage")
def usage_summary(request: Request, course_id: str | None = None):
    database = request.app.state.database
    return generation_usage.summary(database, provider_selection(request), course_id)


@router.put("/api/usage/settings")
def usage_settings(value: generation_usage.UsageSettings, request: Request):
    database = request.app.state.database
    return generation_usage.save_settings(database, provider_selection(request), value)


@router.post("/api/usage/reset-period")
def reset_period(value: generation_usage.UsageSettings, request: Request):
    database = request.app.state.database
    return generation_usage.save_settings(database, provider_selection(request), value, reset=True)


@router.post("/api/provider-check")
async def probe(request: Request):
    database = request.app.state.database
    provider_factory = request.app.state.provider_factory
    with database.connect() as connection:
        require_study_access(connection)
    provider = provider_factory(request.headers)
    token = generation_usage.current_meter.set(
        generation_usage.UsageMeter(database, None, "ConnectionCheck")
    )
    budget_token = generation_usage.output_budget.set(128)

    def validate(value):
        if value["text"] != "ready":
            raise ContentValidationError(
                [
                    {
                        "type": "capability",
                        "message": "Return the exact string ready in the text field.",
                    }
                ]
            )

    try:
        await provider.generate(
            'Check JSON output capability. Return exactly {"text":"ready"} and nothing else.',
            "Do not access documents or generate a lesson.",
            generation_usage.ConnectionProbe,
            validator=validate,
        )
    except DomainError as error:
        raise DomainError(
            f"Connection/JSON capability check failed: {error}", error.status
        ) from None
    finally:
        generation_usage.current_meter.reset(token)
        generation_usage.output_budget.reset(budget_token)
    return {
        "ok": True,
        "capabilities": [
            "credentials accepted",
            "selected endpoint/model",
            "validated JSON output",
        ],
        "notice": "This small API request may be billed. It does not establish lesson quality or guarantee document context capacity.",
    }
