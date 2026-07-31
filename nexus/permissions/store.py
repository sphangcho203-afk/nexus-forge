from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from nexus.constants import DEFAULT_PERMISSION_GRANTS_PATH


class PermissionGrantStore:
    """Repository-scoped, tool-specific approval grants."""

    def __init__(self, path: Path = DEFAULT_PERMISSION_GRANTS_PATH) -> None:
        self.path = path

    @staticmethod
    def _workspace_key(workspace: Path) -> str:
        return str(workspace.resolve())

    def _load(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {"version": 1, "workspaces": {}}
        if not isinstance(payload, dict) or not isinstance(payload.get("workspaces"), dict):
            return {"version": 1, "workspaces": {}}
        return payload

    def allows(self, workspace: Path, tool: str, risk: str) -> bool:
        if risk in {"system_change", "destructive", "sensitive"}:
            return False
        payload = self._load()
        workspace_data = payload["workspaces"].get(self._workspace_key(workspace), {})
        tools = workspace_data.get("tools", []) if isinstance(workspace_data, dict) else []
        return tool in tools

    def grant(self, workspace: Path, tool: str, risk: str) -> None:
        if not tool or risk in {"system_change", "destructive", "sensitive"}:
            return
        payload = self._load()
        workspaces = payload.setdefault("workspaces", {})
        key = self._workspace_key(workspace)
        workspace_data = workspaces.setdefault(key, {"tools": []})
        tools = workspace_data.setdefault("tools", [])
        if tool not in tools:
            tools.append(tool)
            tools.sort()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(temp, 0o600)
        temp.replace(self.path)
