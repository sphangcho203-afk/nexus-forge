from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from nexus.constants import DEFAULT_AUTH_PATH
from nexus.exceptions import ConfigurationError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class StoredCredential:
    provider: str
    api_key: str
    updated_at: str


class CredentialStore:
    """Small local credential store protected by OS file permissions.

    Values are not encrypted at rest. The file is created with mode 0600 and its
    parent directory with mode 0700. This is intentionally transparent so users
    understand the boundary instead of being sold decorative cryptography.
    """

    def __init__(self, path: Path = DEFAULT_AUTH_PATH) -> None:
        self.path = path

    def _ensure_parent(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass

    def _load_raw(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "providers": {}}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigurationError(f"Invalid credential store at {self.path}: {exc}") from exc
        if not isinstance(raw, dict) or not isinstance(raw.get("providers", {}), dict):
            raise ConfigurationError(f"Invalid credential store structure at {self.path}")
        raw.setdefault("version", 1)
        raw.setdefault("providers", {})
        return raw

    def _save_raw(self, raw: dict[str, Any]) -> None:
        self._ensure_parent()
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(raw, indent=2, sort_keys=True), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def get(self, provider: str) -> str | None:
        entry = self._load_raw()["providers"].get(provider)
        if not isinstance(entry, dict):
            return None
        value = entry.get("api_key")
        return str(value) if value else None

    def set(self, provider: str, api_key: str) -> None:
        cleaned = api_key.strip()
        if not cleaned:
            raise ValueError("API key cannot be empty")
        raw = self._load_raw()
        raw["providers"][provider] = {"api_key": cleaned, "updated_at": _now()}
        self._save_raw(raw)

    def delete(self, provider: str) -> bool:
        raw = self._load_raw()
        existed = provider in raw["providers"]
        raw["providers"].pop(provider, None)
        if existed:
            self._save_raw(raw)
        return existed

    def providers(self) -> list[str]:
        return sorted(self._load_raw()["providers"])


    def inspect(self) -> dict[str, Any]:
        try:
            raw = self._load_raw()
            return {"valid": True, "providers": len(raw.get("providers", {})), "path": str(self.path)}
        except ConfigurationError as exc:
            return {"valid": False, "providers": 0, "path": str(self.path), "error": str(exc)}

    def quarantine_corrupt(self) -> Path | None:
        state = self.inspect()
        if state["valid"] or not self.path.exists():
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        os.replace(self.path, destination)
        try:
            os.chmod(destination, 0o600)
        except OSError:
            pass
        return destination

    def metadata(self) -> list[dict[str, str]]:
        rows: list[dict[str, str]] = []
        for provider, entry in sorted(self._load_raw()["providers"].items()):
            if isinstance(entry, dict):
                rows.append({
                    "provider": provider,
                    "updated_at": str(entry.get("updated_at", "unknown")),
                    "status": "saved" if entry.get("api_key") else "empty",
                })
        return rows
