from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator

import httpx

from nexus.providers.base import BaseProvider, Message, ProviderResponse
from nexus.exceptions import AuthenticationError, ProviderError, RateLimitError


def _join_endpoint(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


class OpenAICompatibleProvider(BaseProvider):
    def __init__(
        self,
        name: str,
        model: str,
        base_url: str,
        api_key_env: str | None,
        timeout_seconds: int = 60,
        api_key: str | None = None,
        *,
        chat_path: str = "/chat/completions",
        headers: dict[str, str] | None = None,
        verify_ssl: bool = True,
        auth_header: str = "Authorization",
        auth_prefix: str = "Bearer ",
    ) -> None:
        self.name, self.model = name, model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self.chat_path = chat_path
        self.custom_headers = dict(headers or {})
        self.verify_ssl = verify_ssl
        self.auth_header = auth_header
        self.auth_prefix = auth_prefix

    def _key(self) -> str | None:
        return self.api_key or (os.getenv(self.api_key_env) if self.api_key_env else None)

    def _headers(self) -> dict[str, str]:
        key = self._key()
        if self.api_key_env and not key:
            raise AuthenticationError(f"No credential saved for {self.name}. Open /credentials.")
        headers = {"Content-Type": "application/json", **self.custom_headers}
        if key:
            headers[self.auth_header] = f"{self.auth_prefix}{key}"
        if self.name == "openrouter":
            headers.setdefault("HTTP-Referer", "https://github.com/nexus-agent/nexus")
            headers.setdefault("X-Title", "NEXUS Agent")
        return headers

    def _payload(self, messages: list[Message], temperature: float, stream: bool) -> dict:
        return {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "stream": stream,
        }

    @staticmethod
    def _raise_for_status(response: httpx.Response, provider: str) -> None:
        if response.status_code in (401, 403):
            raise AuthenticationError(f"{provider} rejected authentication")
        if response.status_code == 429:
            raise RateLimitError(f"{provider} rate limit or quota reached")
        if response.status_code == 404:
            raise ProviderError(f"{provider} model or endpoint was not found")
        if response.is_error:
            detail = response.text.replace("\n", " ")[:300]
            raise ProviderError(f"{provider} HTTP {response.status_code}: {detail}")

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
                response = await client.post(
                    _join_endpoint(self.base_url, self.chat_path),
                    headers=self._headers(),
                    json=self._payload(messages, temperature, False),
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} request failed: {exc}") from exc
        self._raise_for_status(response, self.name)
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed response from {self.name}") from exc
        return ProviderResponse(
            content=content,
            model=data.get("model", self.model),
            provider=self.name,
            usage=data.get("usage") or {},
            raw=data,
        )

    async def stream(self, messages: list[Message], *, temperature: float = 0.1) -> AsyncIterator[str]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
                async with client.stream(
                    "POST",
                    _join_endpoint(self.base_url, self.chat_path),
                    headers=self._headers(),
                    json=self._payload(messages, temperature, True),
                ) as response:
                    if response.is_error:
                        await response.aread()
                    self._raise_for_status(response, self.name)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            data = json.loads(payload)
                            chunk = data["choices"][0].get("delta", {}).get("content")
                        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                            continue
                        if chunk:
                            yield chunk
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} streaming request failed: {exc}") from exc
