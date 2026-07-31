from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator

import httpx

from nexus.providers.base import BaseProvider, Message, ProviderResponse
from nexus.exceptions import AuthenticationError, ProviderError, RateLimitError


def _join_endpoint(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


class GeminiProvider(BaseProvider):
    def __init__(
        self,
        model: str,
        api_key_env: str = "GEMINI_API_KEY",
        timeout_seconds: int = 60,
        api_key: str | None = None,
        *,
        name: str = "gemini",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        headers: dict[str, str] | None = None,
        verify_ssl: bool = True,
    ) -> None:
        self.name = name
        self.model, self.api_key_env, self.timeout_seconds = model, api_key_env, timeout_seconds
        self.api_key = api_key
        self.base_url = base_url
        self.custom_headers = dict(headers or {})
        self.verify_ssl = verify_ssl

    def _key(self) -> str:
        key = self.api_key or os.getenv(self.api_key_env)
        if not key:
            raise AuthenticationError(f"No {self.name} credential saved. Open /credentials.")
        return key

    @staticmethod
    def _contents(messages: list[Message]) -> tuple[str, list[dict]]:
        system = "\n".join(m.content for m in messages if m.role == "system")
        contents = []
        for message in messages:
            if message.role == "system":
                continue
            role = "model" if message.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message.content}]})
        return system, contents

    def _check(self, response: httpx.Response) -> None:
        if response.status_code in (401, 403):
            raise AuthenticationError(f"{self.name} rejected authentication")
        if response.status_code == 429:
            raise RateLimitError(f"{self.name} rate limit or quota reached")
        if response.status_code == 404:
            raise ProviderError(f"{self.name} model was not found or is unavailable")
        if response.is_error:
            detail = response.text.replace("\n", " ")[:300]
            raise ProviderError(f"{self.name} HTTP {response.status_code}: {detail}")

    def _payload(self, messages: list[Message], temperature: float) -> dict:
        system, contents = self._contents(messages)
        payload: dict = {"contents": contents, "generationConfig": {"temperature": temperature}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        return payload

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        url = _join_endpoint(self.base_url, f"/models/{self.model}:generateContent")
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
                response = await client.post(
                    url,
                    params={"key": self._key()},
                    headers=self.custom_headers,
                    json=self._payload(messages, temperature),
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} request failed: {exc}") from exc
        self._check(response)
        data = response.json()
        try:
            content = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed response from {self.name}") from exc
        return ProviderResponse(content=content, model=self.model, provider=self.name, raw=data)

    async def stream(self, messages: list[Message], *, temperature: float = 0.1) -> AsyncIterator[str]:
        url = _join_endpoint(self.base_url, f"/models/{self.model}:streamGenerateContent")
        params = {"key": self._key(), "alt": "sse"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, verify=self.verify_ssl) as client:
                async with client.stream(
                    "POST",
                    url,
                    params=params,
                    headers=self.custom_headers,
                    json=self._payload(messages, temperature),
                ) as response:
                    if response.is_error:
                        await response.aread()
                    self._check(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        try:
                            data = json.loads(line[5:].strip())
                            parts = data["candidates"][0]["content"]["parts"]
                        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                            continue
                        chunk = "".join(part.get("text", "") for part in parts)
                        if chunk:
                            yield chunk
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} streaming request failed: {exc}") from exc
