"""Provider HTTP transport, connection selection and OS credential storage."""

import hashlib
import json
import os
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Protocol, TypeVar
from urllib.parse import urlparse

import httpx
import keyring
from pydantic import BaseModel

from backend.errors import DomainError
from backend.generation.engine import generate_structured
from backend.generation.usage import current_meter, output_budget
from backend.runtime import event, stream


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


Output = TypeVar("Output", bound=BaseModel)


MODEL_SUGGESTIONS = {"deepseek": ["deepseek-flash", "deepseek-v4-pro"]}


class AIProvider(Protocol):
    async def generate(
        self, system: str, prompt: str, output: type[Output], *, validator=None, on_attempt=None
    ) -> Output: ...


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    model: str
    api_key: str = ""
    base_url: str = ""

    @classmethod
    def from_headers(cls, headers):
        default_provider = os.getenv("COEUS_PROVIDER", "openai").strip().lower()
        provider = (headers.get("x-ai-provider") or default_provider).strip().lower()
        model = (headers.get("x-ai-model") or "").strip()
        # Switching providers must not reuse an unrelated model from .env.
        if not model and provider == default_provider:
            model = os.getenv("COEUS_MODEL", "").strip()
        if not model and provider in MODEL_SUGGESTIONS:
            model = MODEL_SUGGESTIONS[provider][0]
        # Never forward a different provider's environment key to a custom endpoint.
        key_name = "COEUS_API_KEY" if provider == "compatible" else f"{provider.upper()}_API_KEY"
        return cls(
            provider=provider,
            model=model,
            api_key=headers.get("x-ai-key") or os.getenv(key_name, ""),
            base_url=(headers.get("x-ai-base-url") or os.getenv("COEUS_BASE_URL", ""))
            if provider == "compatible"
            else "",
        )


class HTTPProvider:
    """JSON over Chat Completions or Anthropic Messages, with strict local validation."""

    ENDPOINTS = {
        "openai": "https://api.openai.com/v1",
        "deepseek": "https://api.deepseek.com",
        "anthropic": "https://api.anthropic.com/v1",
    }

    def __init__(self, config: ProviderConfig, transport=None):
        self.config = config
        self.transport = transport
        if config.provider not in {*self.ENDPOINTS, "compatible"}:
            raise DomainError("Choose openai, deepseek, anthropic, or compatible.")
        if not config.model:
            raise DomainError("Set an AI model in the UI or COEUS_MODEL.")
        if config.provider == "deepseek" and config.model.casefold() == "deepseek":
            raise DomainError(
                "DeepSeek is the provider name, not an API model ID. "
                "In the Model field, use deepseek-flash or deepseek-v4-pro "
                "(or another model ID supported by your DeepSeek account)."
            )
        if not config.api_key and config.provider != "compatible":
            raise DomainError(
                "Provide an API key in the UI or the provider's environment variable."
            )
        self.base_url = (
            config.base_url if config.provider == "compatible" else self.ENDPOINTS[config.provider]
        )
        parsed = urlparse(self.base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise DomainError(
                "The provider base URL must be an HTTP(S) URL without credentials or query parameters."
            )
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise DomainError("Remote model endpoints require HTTPS.")

    async def generate(
        self, system: str, prompt: str, output: type[Output], *, validator=None, on_attempt=None
    ) -> Output:
        return await generate_structured(
            self._request, system, prompt, output, validator=validator, on_attempt=on_attempt
        )

    async def _request(self, system, messages):
        started = time.monotonic()
        headers = {}
        payload = {"model": self.config.model, "messages": messages}
        if self.config.provider == "anthropic":
            path = "/messages"
            headers.update({"x-api-key": self.config.api_key, "anthropic-version": "2023-06-01"})
            payload.update({"system": system, "max_tokens": 12000})
        else:
            path = "/chat/completions"
            if self.config.api_key:
                headers["Authorization"] = f"Bearer {self.config.api_key}"
            payload["messages"] = [{"role": "system", "content": system}, *messages]
            payload["response_format"] = {"type": "json_object"}
            if (
                self.config.provider == "deepseek"
                and self.config.model in MODEL_SUGGESTIONS["deepseek"]
            ):
                payload.update({"thinking": {"type": "disabled"}, "max_tokens": 16000})
        meter = current_meter.get()
        if output_budget.get() is not None:
            payload[
                "max_completion_tokens" if self.config.provider == "openai" else "max_tokens"
            ] = output_budget.get()
        ticket = meter.begin(self.config) if meter else None
        try:
            async with httpx.AsyncClient(timeout=180, transport=self.transport) as client:
                callback = stream.get()
                if callback:
                    callback("")
                    payload["stream"] = True
                    if self.config.provider in {"openai", "deepseek"}:
                        payload["stream_options"] = {"include_usage": True}
                    async with client.stream(
                        "POST", self.base_url.rstrip("/") + path, headers=headers, json=payload
                    ) as response:
                        if response.is_error:
                            await response.aread()
                        response.raise_for_status()
                        if "application/json" in response.headers.get("content-type", ""):
                            # Some compatible servers accept stream=True but return one
                            # normal response. Validate it without making a second request.
                            await response.aread()
                            data = response.json()
                        else:
                            data = await self._collect_stream(response, callback)
                else:
                    response = await client.post(
                        self.base_url.rstrip("/") + path, headers=headers, json=payload
                    )
                    response.raise_for_status()
                    data = response.json()
            if meter:
                meter.finish(ticket, data.get("usage"))
            event(
                "provider.response",
                provider=self.config.provider,
                model=self.config.model,
                status=response.status_code,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            if self.config.provider == "anthropic":
                if data.get("stop_reason") != "end_turn":
                    raise DomainError(
                        "Model generation did not finish. Use a smaller document or concept.",
                        502,
                        recovery="content",
                    )
                return "".join(
                    block["text"] for block in data["content"] if block["type"] == "text"
                )
            choice = data["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise DomainError(
                    "Model generation did not finish. Use a smaller document or concept.",
                    502,
                    recovery="content",
                )
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("Missing text response")
            return content
        except httpx.TimeoutException:
            event("provider.timeout", provider=self.config.provider, model=self.config.model)
            raise DomainError(
                "The model timed out. No learning progress was changed; the provider may have billed the request.",
                504,
                recovery="provider",
            ) from None
        except httpx.HTTPStatusError as error:
            event(
                "provider.rejected_request",
                provider=self.config.provider,
                model=self.config.model,
                status=error.response.status_code,
            )
            raise self._provider_error(error.response) from None
        except (httpx.RequestError, ValueError, KeyError, IndexError, TypeError):
            # Do not expose provider response bodies: they can contain credentials or source data.
            raise DomainError("Could not read the model provider response.", 502) from None
        finally:
            if meter:
                meter.finish(ticket)

    async def _collect_stream(self, response, callback):
        text, finish, usage = "", None, {}
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if raw == "[DONE]":
                break
            if not raw:
                continue
            data = json.loads(raw)
            usage.update(data.get("usage") or {})
            if data.get("type") == "message_start":
                usage.update(data.get("message", {}).get("usage") or {})
            if data.get("error") or data.get("type") == "error":
                raise DomainError(
                    "The provider reported an error while streaming. Your saved message can be retried.",
                    502,
                )
            chunk = ""
            if self.config.provider == "anthropic":
                if (
                    data.get("type") == "content_block_delta"
                    and data.get("delta", {}).get("type") == "text_delta"
                ):
                    chunk = data["delta"].get("text", "")
                elif data.get("type") == "message_delta":
                    finish = data.get("delta", {}).get("stop_reason")
            elif data.get("choices"):
                choice = data["choices"][0]
                chunk = choice.get("delta", {}).get("content") or ""
                finish = choice.get("finish_reason") or finish
            if not isinstance(chunk, str):
                raise ValueError("Invalid text delta")
            if chunk:
                text += chunk
                callback(text)
        if self.config.provider == "anthropic":
            return {
                "stop_reason": finish,
                "content": [{"type": "text", "text": text}],
                "usage": usage,
            }
        return {
            "choices": [{"finish_reason": finish, "message": {"content": text}}],
            "usage": usage,
        }

    def _provider_error(self, response):
        """Classify provider diagnostics without reflecting arbitrary private response text."""
        status = response.status_code
        prefix = f"Model provider returned HTTP {status}. "
        if status == 401:
            return DomainError(
                prefix
                + "The provider rejected the API key. Check that the key belongs to the selected provider.",
                502,
                recovery="connection",
            )
        if status == 402:
            return DomainError(
                prefix
                + "The provider reports insufficient account balance. Check your API account's credits.",
                502,
                recovery="balance",
            )
        if status == 429:
            return DomainError(
                prefix
                + "The provider rate limit or usage quota was reached. Check your account limits and try later.",
                502,
                recovery="provider",
            )
        try:
            data = response.json()
            error = data.get("error", {}) if isinstance(data, dict) else {}
            if not isinstance(error, dict):
                error = {}
            message = str(error.get("message", "")).casefold()
            parameter = error.get("param")
        except ValueError:
            message, parameter = "", None
        if status in {400, 404, 422}:
            if parameter == "model" or (
                "model" in message
                and any(
                    term in message
                    for term in (
                        "invalid",
                        "not exist",
                        "not found",
                        "unavailable",
                        "not available",
                        "not supported",
                        "unsupported",
                    )
                )
            ):
                hint = "The provider rejected the model ID. Enter an API model ID, not the provider's display name."
                if self.config.provider == "deepseek":
                    hint += " DeepSeek model suggestions: deepseek-flash or deepseek-v4-pro."
            elif any(
                term in message
                for term in (
                    "context length",
                    "context window",
                    "maximum context",
                    "too many tokens",
                    "input too long",
                    "max_tokens",
                )
            ):
                hint = "The request exceeds the model's token or context limit. Split the PDF into smaller files or choose a model with a larger context window."
            elif parameter == "response_format" or "response_format" in message:
                hint = "The model rejected JSON-object output. Choose a model/endpoint that supports response_format=json_object."
            elif parameter == "messages" or any(
                term in message for term in ("invalid messages", "invalid role", "messages must")
            ):
                hint = "The provider rejected the conversation format. Check that the model endpoint supports Chat Completions."
            else:
                hint = "The provider rejected the request format or parameters. Check the exact API model ID and the selected endpoint; this status does not by itself mean the API key is invalid."
        else:
            hint = "The provider could not process the request. Check its service status and endpoint configuration."
        recovery = "provider" if status >= 500 or status == 408 else "connection"
        if "context limit" in hint:
            recovery = "context"
        return DomainError(prefix + hint, 502, recovery=recovery)

    async def list_models(self):
        """Fetch account-visible IDs without sending learner content or generating tokens."""
        headers = {}
        if self.config.provider == "anthropic":
            headers = {"x-api-key": self.config.api_key, "anthropic-version": "2023-06-01"}
        elif self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                response = await client.get(self.base_url.rstrip("/") + "/models", headers=headers)
                response.raise_for_status()
                data = response.json()
            return sorted({item["id"] for item in data["data"] if isinstance(item.get("id"), str)})
        except httpx.HTTPStatusError as error:
            raise self._provider_error(error.response) from None
        except (httpx.RequestError, ValueError, KeyError, TypeError):
            raise DomainError(
                "Could not load the provider's model list. You can still enter a custom model ID.",
                502,
            ) from None
