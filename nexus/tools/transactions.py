from __future__ import annotations

import difflib
import os
from pathlib import Path
from typing import Any

from nexus.permissions.risk import RiskLevel
from nexus.runtime.checkpoints import CheckpointManager
from nexus.tools.base import BaseTool, ToolResult
from nexus.utils.paths import resolve_in_workspace


class AtomicEditTool(BaseTool):
    name = "atomic_edit"
    description = "Apply multiple UTF-8 file replacements as one rollback-capable workspace transaction"
    risk = RiskLevel.WORKSPACE_WRITE
    modifies_state = True

    def __init__(self, workspace: Path, checkpoints: CheckpointManager, protect_secrets: bool = True) -> None:
        self.workspace = workspace.resolve()
        self.checkpoints = checkpoints
        self.protect_secrets = protect_secrets

    @property
    def schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "changes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                        "required": ["path", "content"],
                    },
                },
                "label": {"type": "string"},
                "session_id": {"type": "string"},
            },
            "required": ["changes"],
        }

    async def run(self, changes: list[dict[str, str]], label: str = "agent edit", session_id: str | None = None, **_: Any) -> ToolResult:
        if not changes:
            return ToolResult(False, "No changes supplied")
        if len(changes) > 100:
            return ToolResult(False, "Transaction exceeds 100-file limit")
        prepared: list[tuple[Path, str, str, str]] = []
        paths: list[str] = []
        total_bytes = 0
        for item in changes:
            raw_path = str(item.get("path") or "").strip()
            content = str(item.get("content") or "")
            if not raw_path:
                return ToolResult(False, "Every change requires a path")
            target = resolve_in_workspace(raw_path, self.workspace, protect_secrets=self.protect_secrets)
            if target.exists() and not target.is_file():
                return ToolResult(False, f"Not a regular file: {raw_path}")
            old = target.read_text(encoding="utf-8") if target.exists() else ""
            total_bytes += len(content.encode("utf-8"))
            if total_bytes > 4_000_000:
                return ToolResult(False, "Transaction exceeds 4 MB content limit")
            diff = "".join(difflib.unified_diff(old.splitlines(True), content.splitlines(True), fromfile=f"a/{raw_path}", tofile=f"b/{raw_path}"))
            prepared.append((target, raw_path, content, diff))
            paths.append(raw_path)
        checkpoint = self.checkpoints.create(paths, label=label, session_id=session_id)
        written: list[str] = []
        try:
            temp_paths: list[tuple[Path, Path]] = []
            for target, raw_path, content, _diff in prepared:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + f".{checkpoint.id}.tmp")
                tmp.write_text(content, encoding="utf-8")
                temp_paths.append((target, tmp))
            for target, tmp in temp_paths:
                os.replace(tmp, target)
                written.append(str(target.relative_to(self.workspace)))
        except Exception:
            self.checkpoints.restore(checkpoint.id, force=True)
            raise
        combined = "\n".join(diff for *_rest, diff in prepared if diff)
        return ToolResult(True, combined or "Transaction applied", {
            "checkpoint_id": checkpoint.id,
            "written": written,
            "files": len(written),
            "bytes": total_bytes,
        })


class CheckpointCreateTool(BaseTool):
    name = "checkpoint_create"
    description = "Create a rollback checkpoint for selected workspace files"
    risk = RiskLevel.READ_ONLY

    def __init__(self, checkpoints: CheckpointManager) -> None:
        self.checkpoints = checkpoints

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"paths": {"type": "array", "items": {"type": "string"}}, "label": {"type": "string"}, "session_id": {"type": "string"}}, "required": ["paths"]}

    async def run(self, paths: list[str], label: str = "manual checkpoint", session_id: str | None = None, **_: Any) -> ToolResult:
        checkpoint = self.checkpoints.create(paths, label=label, session_id=session_id)
        return ToolResult(True, f"Created {checkpoint.id} for {len(checkpoint.files)} files", {"checkpoint_id": checkpoint.id, "files": len(checkpoint.files)})


class CheckpointRestoreTool(BaseTool):
    name = "checkpoint_restore"
    description = "Restore files from a NEXUS checkpoint"
    risk = RiskLevel.WORKSPACE_WRITE
    modifies_state = True

    def __init__(self, checkpoints: CheckpointManager) -> None:
        self.checkpoints = checkpoints

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"checkpoint_id": {"type": "string"}}, "required": ["checkpoint_id"]}

    async def run(self, checkpoint_id: str, **_: Any) -> ToolResult:
        result = self.checkpoints.restore(checkpoint_id)
        return ToolResult(True, f"Restored checkpoint {checkpoint_id}", result)
