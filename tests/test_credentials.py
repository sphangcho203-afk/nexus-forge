import os
from pathlib import Path

from nexus.auth.store import CredentialStore
from nexus.config.models import NexusConfig
from nexus.providers.registry import ProviderRegistry


def test_credential_store_round_trip_and_permissions(tmp_path: Path):
    path = tmp_path / "nexus" / "auth.json"
    store = CredentialStore(path)
    store.set("gemini", "secret-key")
    assert store.get("gemini") == "secret-key"
    assert store.providers() == ["gemini"]
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    assert store.delete("gemini") is True
    assert store.get("gemini") is None


def test_registry_reads_saved_credential(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    store = CredentialStore(tmp_path / "auth.json")
    store.set("gemini", "saved-key")
    registry = ProviderRegistry(NexusConfig(), store)
    provider = registry.create("gemini", "gemini-test")
    assert provider.api_key == "saved-key"
    assert registry.connected("gemini") is True
