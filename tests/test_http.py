import socket

import httpx
import pytest

from nexus.tools.http import MAX_BYTES, _read_limited, validate_public_url


def test_blocks_localhost():
    with pytest.raises(ValueError):
        validate_public_url("http://localhost/test")


def test_blocks_private_dns(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))
        ],
    )
    with pytest.raises(ValueError):
        validate_public_url("http://example.invalid/test")


def test_blocks_url_credentials():
    with pytest.raises(ValueError):
        validate_public_url("https://user:password@example.com/")


@pytest.mark.asyncio
async def test_read_limited_stops_after_limit_plus_one_bytes():
    response = httpx.Response(200, content=b"x" * (MAX_BYTES + 100))
    data, truncated = await _read_limited(response, MAX_BYTES)

    assert len(data) == MAX_BYTES
    assert truncated is True


@pytest.mark.asyncio
async def test_read_limited_reports_complete_small_response():
    response = httpx.Response(200, content=b"small response")
    data, truncated = await _read_limited(response, MAX_BYTES)

    assert data == b"small response"
    assert truncated is False
