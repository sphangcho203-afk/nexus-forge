from __future__ import annotations

import os

import httpx

from nexus.providers.base import BaseProvider, Message, ProviderResponse
from nexus.exceptions import AuthenticationError, ProviderError, RateLimitError


def _join_endpoint(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


class AnthropicProvider(BaseProvider):
    def __init__(
        self,
        model: str,
        api_key_env: str = "ANTHROPIC_API_KEY",
        timeout_seconds: int = 60,
        api_key: str | None = None,
        *,
        name: str = "anthropic",
        base_url: str = "https://api.anthropic.com/v1",
        messages_path: str = "/messages",
        headers: dict[str, str] | None = None,
        verify_ssl: bool = True,
    ) -> None:
        self.name = name
        self.model, self.api_key_env, self.timeout_seconds = model, api_key_env, timeout_seconds
        self.api_key = api_key
        self.base_url = base_url
        self.messages_path = messages_path
        self.custom_headers = dict(headers or {})
        self.verify_ssl = verify_ssl

    def _headers(self) -> dict[str, str]:
        key = self.api_key or os.getenv(self.api_key_env)
        if not key:
            raise AuthenticationError(f"No {self.name} credential saved. Open /credentials.")
        return {
            **self.custom_headers,
            "x-api-key": key,
            "anthropic-version": self.custom_headers.get("anthropic-version", "2023-06-01"),
            "content-type": "application/json",
        }

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        system = "\n".join(m.content for m in messages if m.role == "system")
        msgs = [{"role": m.role, "content": m.content} for m in messages if m.role in {"user", "assistant"}]
        payload = {"model": self.model, "max_tokens": 4096, "temperature": temperature, "system": system, "messages": msgs}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
                response = await client.post(
                    _join_endpoint(self.base_url, self.messages_path),
                    headers=self._headers(),
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} request failed: {exc}") from exc
        if response.status_code in (401, 403):
            raise AuthenticationError(f"{self.name} rejected authentication")
        if response.status_code == 429:
            raise RateLimitError(f"{self.name} rate limit or quota reached")
        if response.is_error:
            detail = response.text.replace("\n", " ")[:300]
            raise ProviderError(f"{self.name} HTTP {response.status_code}: {detail}")
        data = response.json()
        content = "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text")
        return ProviderResponse(content=content, model=data.get("model", self.model), provider=self.name, usage=data.get("usage") or {}, raw=data)
