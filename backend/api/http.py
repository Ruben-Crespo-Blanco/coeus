"""Shared HTTP boundaries, error responses and provider selection."""

import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.errors import DomainError
from backend.generation.providers import ProviderConfig, saved_preferences
from backend.runtime import event, request_id

STATIC = Path(__file__).resolve().parents[1] / "static"


def register_http(app):
    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse(
                {"detail": "Only same-origin browser requests are allowed."}, status_code=403
            )
        identifier = uuid4().hex
        token = request_id.set(identifier)
        started = time.monotonic()
        try:
            response = await call_next(request)
            event(
                "http.request",
                method=request.method,
                route=getattr(request.scope.get("route"), "path", "unmatched"),
                status=response.status_code,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        except Exception as error:
            event("http.unhandled_error", error_type=type(error).__name__)
            raise
        finally:
            request_id.reset(token)
        response.headers["X-Request-ID"] = identifier
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.url.path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
            # FastAPI's built-in documentation uses CDN assets and inline bootstrap code.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: https://fastapi.tiangolo.com; "
                "connect-src 'self'; frame-ancestors 'none'"
            )
        if response.headers.get("content-type", "").startswith("application/pdf"):
            response.headers["Content-Security-Policy"] = (
                "sandbox; default-src 'none'; frame-ancestors 'self'"
            )
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, error):
        event("application.error", error_type=type(error).__name__, status=error.status)
        return JSONResponse(
            {"detail": str(error), "request_id": request_id.get()}, status_code=error.status
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation reports must never echo an API key from a settings request.
        return JSONResponse(
            {
                "detail": [{"loc": item["loc"], "type": item["type"]} for item in error.errors()],
                "request_id": request_id.get(),
            },
            status_code=422,
        )


def provider_config(request):
    if request.app.state.provider_factory is request.app.state.default_provider_factory:
        from backend.generation.providers import resolve_provider

        value = resolve_provider(
            request.app.state.database, request.app.state.credentials, request.headers
        )
        return {key: getattr(value, key) for key in ("provider", "model", "base_url")}
    provider = request.app.state.provider_factory(request.headers)
    value = getattr(provider, "config", None)
    return {
        key: getattr(value, key)
        for key in ("provider", "model", "base_url")
        if value and hasattr(value, key)
    }


def generation_factory(request):
    """Capture routes without resolving credentials when saved content needs no model."""
    from backend.generation.routing import snapshot

    captured = snapshot(request.app.state.database, {})
    selection = provider_selection(request)
    selected_headers = {
        "x-ai-provider": selection.provider,
        "x-ai-model": selection.model,
        "x-ai-base-url": selection.base_url,
    }
    if request.headers.get("x-ai-key"):
        selected_headers["x-ai-key"] = request.headers["x-ai-key"]
    config = None

    def factory():
        nonlocal config
        if config is None:
            if request.app.state.provider_factory is request.app.state.default_provider_factory:
                from backend.generation.providers import resolve_provider

                value = resolve_provider(
                    request.app.state.database, request.app.state.credentials, selected_headers
                )
                base = {key: getattr(value, key) for key in ("provider", "model", "base_url")}
            else:
                base = provider_config(request)
            config = {**base, **captured}
        return request.app.state.routed_provider(config)

    return factory


def provider_selection(request):
    database = request.app.state.database
    config = ProviderConfig.from_headers(request.headers)
    saved = saved_preferences(database, config.provider)
    return replace(
        config,
        model=request.headers.get("x-ai-model") or saved.get("model") or config.model,
        base_url=(request.headers.get("x-ai-base-url") or saved.get("base_url") or config.base_url)
        if config.provider == "compatible"
        else "",
        api_key="",
    )
