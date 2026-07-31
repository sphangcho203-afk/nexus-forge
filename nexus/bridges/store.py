from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


class BridgeSessionStore:
    """Persist only external session identifiers, never external credentials."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> dict[str, dict[str, str]]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        result: dict[str, dict[str, str]] = {}
        for nexus_session, value in raw.items():
            if not isinstance(value, dict):
                continue
            result[str(nexus_session)] = {
                str(bridge): str(external)
                for bridge, external in value.items()
                if isinstance(bridge, str) and isinstance(external, str) and external.strip()
            }
        return result

    def _save(self, data: dict[str, dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def get(self, nexus_session: str, bridge: str) -> str | None:
        return self._load().get(nexus_session, {}).get(bridge)

    def set(self, nexus_session: str, bridge: str, external_session: str) -> None:
        external_session = external_session.strip()
        if not nexus_session or not bridge or not external_session:
            return
        data = self._load()
        data.setdefault(nexus_session, {})[bridge] = external_session
        self._save(data)

    def clear(self, nexus_session: str, bridge: str | None = None) -> None:
        data = self._load()
        if bridge is None:
            data.pop(nexus_session, None)
        elif nexus_session in data:
            data[nexus_session].pop(bridge, None)
            if not data[nexus_session]:
                data.pop(nexus_session, None)
        self._save(data)

    def inspect(self) -> dict[str, Any]:
        data = self._load()
        return {
            "sessions": len(data),
            "mappings": sum(len(value) for value in data.values()),
            "path": str(self.path),
        }
