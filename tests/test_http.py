import socket
import pytest
from nexus.tools.http import validate_public_url

def test_blocks_localhost():
    with pytest.raises(ValueError): validate_public_url("http://localhost/test")

def test_blocks_private_dns(monkeypatch):
    monkeypatch.setattr(socket,"getaddrinfo",lambda *a,**k:[(socket.AF_INET,socket.SOCK_STREAM,6,"",("127.0.0.1",80))])
    with pytest.raises(ValueError): validate_public_url("http://example.invalid/test")
