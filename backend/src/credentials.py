"""Provider preferences in SQLite; API keys in the operating system's keyring."""

import hashlib
import os
from dataclasses import replace
from datetime import datetime, timezone

import keyring

from backend.src.errors import DomainError
from backend.src.observability import event
from backend.src.providers import HTTPProvider, ProviderConfig


class CredentialStore:
    def __init__(self, data_dir, backend=None):
        self.backend = backend or keyring
        self.service = "coeus:" + hashlib.sha256(str(data_dir.resolve()).encode()).hexdigest()[:24]

    def _identity(self, provider, base_url):
        endpoint = base_url.rstrip("/") if provider == "compatible" else ""
        return provider + ":" + hashlib.sha256(endpoint.encode()).hexdigest()

    def get(self, provider, base_url=""):
        try:
            return self.backend.get_password(self.service, self._identity(provider, base_url)) or ""
        except Exception:
            raise DomainError(
                "The operating system credential store is unavailable. Unlock or configure your system keyring and try again.",
                503,
            ) from None

    def save(self, provider, base_url, secret):
        try:
            self.backend.set_password(self.service, self._identity(provider, base_url), secret)
        except Exception:
            raise DomainError(
                "The API key could not be saved in the operating system credential store. No plaintext fallback was used.",
                503,
            ) from None
        event("credentials.saved", provider=provider)

    def delete(self, provider, base_url=""):
        try:
            if self.get(provider, base_url):
                self.backend.delete_password(self.service, self._identity(provider, base_url))
        except DomainError:
            raise
        except Exception:
            raise DomainError(
                "The saved API key could not be removed from the system credential store.", 503
            ) from None
        event("credentials.removed", provider=provider)


def saved_preferences(database, provider):
    if provider not in {*HTTPProvider.ENDPOINTS, "compatible"}:
        raise DomainError("Unknown AI provider.")
    with database.connect() as connection:
        row = connection.execute(
            "SELECT model, base_url FROM provider_settings WHERE provider = ?", (provider,)
        ).fetchone()
    return dict(row) if row else {}


def resolve_provider(database, credentials, headers, *, persist=True):
    config = ProviderConfig.from_headers(headers)
    saved = saved_preferences(database, config.provider)
    model = headers.get("x-ai-model") or saved.get("model") or config.model
    base_url = (
        (headers.get("x-ai-base-url") or saved.get("base_url") or config.base_url)
        if config.provider == "compatible"
        else ""
    )
    explicit_key = (headers.get("x-ai-key") or "").strip()
    # A custom endpoint never receives credentials belonging to a different endpoint.
    environment_key = config.api_key
    if config.provider == "compatible" and base_url.rstrip("/") != os.getenv(
        "COEUS_BASE_URL", ""
    ).rstrip("/"):
        environment_key = ""
    secret = explicit_key or credentials.get(config.provider, base_url) or environment_key
    config = replace(config, model=model, base_url=base_url, api_key=secret)
    # Validate the endpoint before storing a new credential for it. A model is not
    # required just to save connection preferences or discover available models.
    HTTPProvider(
        replace(config, model=model or "model-discovery", api_key=secret or "validation-only")
    )
    if persist:
        if explicit_key:
            credentials.save(config.provider, base_url, explicit_key)
        with database.connect() as connection:
            connection.execute(
                "INSERT INTO provider_settings VALUES (?, ?, ?, ?) ON CONFLICT(provider) DO UPDATE SET model = excluded.model, base_url = excluded.base_url, updated_at = excluded.updated_at",
                (config.provider, model, base_url, datetime.now(timezone.utc).isoformat()),
            )
    return config


def public_preferences(database, credentials, provider):
    saved = saved_preferences(database, provider)
    config = ProviderConfig.from_headers({"x-ai-provider": provider})
    base_url = saved.get("base_url", config.base_url) if provider == "compatible" else ""
    model = saved.get("model") or config.model
    stored_key = credentials.get(provider, base_url) if provider != "compatible" or base_url else ""
    environment_key = config.api_key
    if provider == "compatible" and base_url.rstrip("/") != os.getenv("COEUS_BASE_URL", "").rstrip(
        "/"
    ):
        environment_key = ""
    return {
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "key_saved": bool(stored_key),
        "key_configured": bool(stored_key or environment_key),
        "has_saved_preferences": bool(saved),
    }
