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
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("Local addresses are blocked")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))}
    except socket.gaierror as exc:
        raise ValueError(f"DNS lookup failed for {host}") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise ValueError(f"Non-public address blocked: {address}")

class HttpGetTool(BaseTool):
    name = "http_get"
    description = "Fetch a public HTTP(S) text resource without following redirects"
    risk = RiskLevel.NETWORK
    @property
    def schema(self):
        return {"type":"object","properties":{"url":{"type":"string"},"max_chars":{"type":"integer"}},"required":["url"]}
    async def run(self, url: str, max_chars: int = 50000, **_: Any) -> ToolResult:
        try:
            validate_public_url(url)
        except ValueError as exc:
            return ToolResult(False, str(exc))
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
                response = await client.get(url, headers={"User-Agent":"NEXUS/0.1"})
        except httpx.HTTPError as exc:
            return ToolResult(False, f"HTTP request failed: {exc}")
        if 300 <= response.status_code < 400:
            return ToolResult(False, "Redirects are disabled to preserve URL safety", {"status":response.status_code,"location":response.headers.get("location")})
        if response.is_error:
            return ToolResult(False, f"HTTP {response.status_code}")
        data = response.content[:MAX_BYTES]
        content_type = response.headers.get("content-type", "")
        if not any(kind in content_type for kind in ("text/", "json", "xml", "javascript")):
            return ToolResult(False, f"Unsupported content type: {content_type}")
        text = data.decode(response.encoding or "utf-8", errors="replace")
        return ToolResult(True, text[:max_chars], {"status":response.status_code,"content_type":content_type,"truncated":len(response.content)>len(data) or len(text)>max_chars})
