from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any

import httpx

from nexus.auth.store import CredentialStore
from nexus.config.models import NexusConfig, ProviderConfig
from nexus.exceptions import AuthenticationError, ProviderError
from nexus.providers.registry import DEFAULT_PROVIDER_MODELS, ProviderRegistry


@dataclass(frozen=True, slots=True)
class ModelInfo:
    id: str
    name: str
    provider: str
    context_length: int | None = None
    description: str = ""
    source: str = "live"
    capabilities: tuple[str, ...] = ()


DEFAULT_MODELS: dict[str, list[str]] = {
    "mock": ["nexus-mock"],
    "gemini": ["gemini-2.5-flash", "gemini-2.5-pro"],
    "anthropic": ["claude-sonnet-4-5"],
    "openai": ["gpt-5", "gpt-5-mini"],
    "openrouter": ["openrouter/auto"],
    "groq": [],
    "together": [],
    "mistral": [],
    "deepseek": [],
    "fireworks": [],
    "xai": [],
    "ollama": [],
    "lmstudio": [],
}


def _join_endpoint(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


class ModelCatalogue:
    def __init__(self, config: NexusConfig, credentials: CredentialStore | None = None) -> None:
        self.config = config
        self.credentials = credentials or CredentialStore()
        self.registry = ProviderRegistry(config, self.credentials)

    def _key(self, provider: str, env_name: str | None) -> str | None:
        return self.credentials.get(provider) or (os.getenv(env_name) if env_name else None)

    @staticmethod
    def _check(response: httpx.Response, provider: str) -> None:
        if response.status_code in {401, 403}:
            raise AuthenticationError(f"{provider} rejected the saved credential")
        if response.is_error:
            detail = response.text.replace("\n", " ")[:240]
            raise ProviderError(f"{provider} model catalogue HTTP {response.status_code}: {detail}")

    async def list(self, provider: str) -> list[ModelInfo]:
        if provider not in self.registry.names():
            raise ProviderError(f"Unknown provider: {provider}")
        profile = self.registry.profile(provider)
        if provider == "mock":
            return [ModelInfo("nexus-mock", "NEXUS Mock", provider, description="Diagnostic provider", source="local")]
        if profile.type == "gemini":
            return await self._gemini(provider, profile)
        if profile.type == "anthropic":
            return await self._anthropic(provider, profile)
        if provider == "ollama":
            return await self._ollama(provider, profile)
        return await self._openai_compatible(provider, profile)

    def _auth_headers(self, provider: str, profile: ProviderConfig) -> dict[str, str]:
        headers = self.registry.request_headers(provider)
        key = self._key(provider, profile.api_key_env)
        if profile.api_key_env and not key:
            raise AuthenticationError(f"No {provider} credential saved. Open /credentials.")
        if key:
            headers[profile.auth_header] = f"{profile.auth_prefix}{key}"
        return headers

    async def _gemini(self, provider: str, profile: ProviderConfig) -> list[ModelInfo]:
        key = self._key(provider, profile.api_key_env or "GEMINI_API_KEY")
        if not key:
            raise AuthenticationError(f"No {provider} credential saved. Open /credentials.")
        base_url = profile.base_url or "https://generativelanguage.googleapis.com/v1beta"
        endpoint = _join_endpoint(base_url, profile.models_path)
        items: list[ModelInfo] = []
        page_token = ""
        async with httpx.AsyncClient(timeout=profile.timeout_seconds, verify=profile.verify_ssl) as client:
            for _ in range(10):
                params: dict[str, Any] = {"key": key, "pageSize": 1000}
                if page_token:
                    params["pageToken"] = page_token
                response = await client.get(endpoint, params=params, headers=self.registry.request_headers(provider))
                self._check(response, provider)
                payload = response.json()
                for raw in payload.get("models", []):
                    methods = raw.get("supportedGenerationMethods", [])
                    if "generateContent" not in methods:
                        continue
                    model_id = str(raw.get("name", "")).removeprefix("models/")
                    if model_id:
                        capabilities = tuple(sorted(str(method) for method in methods))
                        items.append(ModelInfo(
                            id=model_id,
                            name=str(raw.get("displayName") or model_id),
                            provider=provider,
                            context_length=raw.get("inputTokenLimit"),
                            description=str(raw.get("description") or ""),
                            capabilities=capabilities,
                        ))
                page_token = str(payload.get("nextPageToken") or "")
                if not page_token:
                    break
        return sorted({item.id: item for item in items}.values(), key=lambda item: item.id)

    async def _anthropic(self, provider: str, profile: ProviderConfig) -> list[ModelInfo]:
        key = self._key(provider, profile.api_key_env or "ANTHROPIC_API_KEY")
        if not key:
            raise AuthenticationError(f"No {provider} credential saved. Open /credentials.")
        base_url = profile.base_url or "https://api.anthropic.com/v1"
        endpoint = _join_endpoint(base_url, profile.models_path)
        headers = {
            **self.registry.request_headers(provider),
            "x-api-key": key,
            "anthropic-version": self.registry.request_headers(provider).get("anthropic-version", "2023-06-01"),
        }
        try:
            async with httpx.AsyncClient(timeout=profile.timeout_seconds, verify=profile.verify_ssl) as client:
                response = await client.get(endpoint, headers=headers)
            self._check(response, provider)
            payload = response.json()
            raw_models = payload.get("data", [])
            items = [
                ModelInfo(
                    id=str(raw.get("id") or ""),
                    name=str(raw.get("display_name") or raw.get("name") or raw.get("id") or ""),
                    provider=provider,
                    description=str(raw.get("description") or ""),
                )
                for raw in raw_models
                if isinstance(raw, dict) and raw.get("id")
            ]
            if items:
                return sorted(items, key=lambda item: item.id)
        except ProviderError as exc:
            # Gateways and older Anthropic-compatible endpoints may not expose a
            # models API. Keep the configured model usable and label it honestly.
            if "HTTP 404" not in str(exc):
                raise
        fallback = profile.default_model or DEFAULT_PROVIDER_MODELS.get("anthropic", "claude-sonnet-4-5")
        return [ModelInfo(fallback, fallback, provider, description="Configured Anthropic model", source="configured")]

    async def _openai_compatible(self, provider: str, profile: ProviderConfig) -> list[ModelInfo]:
        if not profile.base_url:
            raise ProviderError(f"{provider} has no base URL configured")
        headers = self._auth_headers(provider, profile)
        endpoint = _join_endpoint(profile.base_url, profile.models_path)
        async with httpx.AsyncClient(timeout=profile.timeout_seconds, verify=profile.verify_ssl) as client:
            response = await client.get(endpoint, headers=headers)
        self._check(response, provider)
        payload = response.json()
        raw_models = payload.get("data", payload if isinstance(payload, list) else [])
        items: list[ModelInfo] = []
        for raw in raw_models:
            if not isinstance(raw, dict):
                continue
            model_id = str(raw.get("id") or raw.get("name") or "")
            if not model_id:
                continue
            supported = raw.get("supported_parameters") or raw.get("capabilities") or []
            if isinstance(supported, dict):
                capabilities = tuple(sorted(str(key) for key, value in supported.items() if value))
            elif isinstance(supported, list):
                capabilities = tuple(sorted(str(item) for item in supported))
            else:
                capabilities = ()
            items.append(ModelInfo(
                id=model_id,
                name=str(raw.get("name") or model_id),
                provider=provider,
                context_length=raw.get("context_length") or raw.get("context_window"),
                description=str(raw.get("description") or ""),
                capabilities=capabilities,
            ))
        if not items:
            fallback = profile.default_model or DEFAULT_PROVIDER_MODELS.get(provider)
            if fallback:
                items = [ModelInfo(fallback, fallback, provider, source="configured")]
        return sorted(items, key=lambda item: item.id)

    async def _ollama(self, provider: str, profile: ProviderConfig) -> list[ModelInfo]:
        # Ollama's native model catalogue sits outside its OpenAI-compatible /v1
        # surface. A custom profile can override models_path if it uses a proxy.
        if provider == "ollama" and profile.models_path == "/models":
            endpoint = "http://127.0.0.1:11434/api/tags"
        else:
            endpoint = _join_endpoint(profile.base_url or "http://127.0.0.1:11434", profile.models_path)
        async with httpx.AsyncClient(timeout=profile.timeout_seconds, verify=profile.verify_ssl) as client:
            response = await client.get(endpoint, headers=self.registry.request_headers(provider))
        self._check(response, provider)
        payload = response.json()
        raw_models = payload.get("models", payload.get("data", []))
        return [
            ModelInfo(str(raw.get("name") or raw.get("id")), str(raw.get("name") or raw.get("id")), provider, source="local")
            for raw in raw_models
            if isinstance(raw, dict) and (raw.get("name") or raw.get("id"))
        ]
