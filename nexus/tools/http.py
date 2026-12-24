import ipaddress
import socket
from typing import Any
from urllib.parse import urlparse

import httpx

from nexus.tools.base import BaseTool, ToolResult
from nexus.permissions.risk import RiskLevel

MAX_BYTES = 1_000_000


def validate_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP(S) URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing embedded credentials are blocked")
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("Local addresses are blocked")
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(
                host, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
        }
    except socket.gaierror as exc:
        raise ValueError(f"DNS lookup failed for {host}") from exc
    if not addresses:
        raise ValueError(f"DNS lookup returned no addresses for {host}")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise ValueError(f"Non-public address blocked: {address}")


async def _read_limited(response: httpx.Response, limit: int) -> tuple[bytes, bool]:
    """Read at most limit + 1 bytes from a streaming response."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        remaining = limit + 1 - size
        if remaining <= 0:
            break
        piece = chunk[:remaining]
        chunks.append(piece)
        size += len(piece)
        if size > limit:
            break
    data = b"".join(chunks)
    return data[:limit], len(data) > limit


class HttpGetTool(BaseTool):
    name = "http_get"
    description = "Fetch a public HTTP(S) text resource without following redirects"
    risk = RiskLevel.NETWORK

    @property
    def schema(self):
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "max_chars": {"type": "integer"},
            },
            "required": ["url"],
        }

    async def run(self, url: str, max_chars: int = 50000, **_: Any) -> ToolResult:
        try:
            validate_public_url(url)
        except ValueError as exc:
            return ToolResult(False, str(exc))

        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
                async with client.stream(
                    "GET", url, headers={"User-Agent": "NEXUS/0.1"}
                ) as response:
                    if 300 <= response.status_code < 400:
                        return ToolResult(
                            False,
                            "Redirects are disabled to preserve URL safety",
                            {
                                "status": response.status_code,
                                "location": response.headers.get("location"),
                            },
                        )
                    if response.is_error:
                        return ToolResult(False, f"HTTP {response.status_code}")
                    content_type = response.headers.get("content-type", "")
                    if not any(
                        kind in content_type
                        for kind in ("text/", "json", "xml", "javascript")
                    ):
                        return ToolResult(
                            False, f"Unsupported content type: {content_type}"
                        )
                    data, byte_truncated = await _read_limited(response, MAX_BYTES)
                    text = data.decode(response.encoding or "utf-8", errors="replace")
                    char_limit = max(1, min(int(max_chars), MAX_BYTES))
                    return ToolResult(
                        True,
                        text[:char_limit],
                        {
                            "status": response.status_code,
                            "content_type": content_type,
                            "truncated": byte_truncated or len(text) > char_limit,
                        },
                    )
        except (httpx.HTTPError, ValueError) as exc:
            return ToolResult(False, f"HTTP request failed: {exc}")
