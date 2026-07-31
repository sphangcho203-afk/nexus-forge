from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Iterable
import uuid

from nexus.exceptions import NexusError
from nexus.utils.paths import resolve_in_workspace


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(slots=True)
class FileSnapshot:
    path: str
    existed: bool
    sha256: str | None
    size: int
    blob: str | None


@dataclass(slots=True)
class Checkpoint:
    id: str
    label: str
    workspace: str
    created_at: str = field(default_factory=_now)
    session_id: str | None = None
    files: list[FileSnapshot] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Checkpoint":
        return cls(
            id=str(raw["id"]), label=str(raw.get("label") or "checkpoint"),
            workspace=str(raw["workspace"]), created_at=str(raw.get("created_at") or _now()),
            session_id=raw.get("session_id"),
            files=[FileSnapshot(**item) for item in raw.get("files", [])],
        )


class CheckpointManager:
    """Content-addressed workspace checkpoints stored outside the repository."""

    def __init__(self, root: Path, workspace: Path) -> None:
        self.root = root.expanduser().resolve()
        self.workspace = workspace.resolve()
        self.blobs = self.root / "blobs"
        self.records = self.root / "records"
        self.blobs.mkdir(parents=True, exist_ok=True)
        self.records.mkdir(parents=True, exist_ok=True)

    def _record_path(self, checkpoint_id: str) -> Path:
        return self.records / f"{checkpoint_id}.json"

    def create(self, paths: Iterable[str], *, label: str, session_id: str | None = None) -> Checkpoint:
        checkpoint = Checkpoint(
            id=f"cp_{uuid.uuid4().hex[:12]}", label=label,
            workspace=str(self.workspace), session_id=session_id,
        )
        seen: set[str] = set()
        for raw_path in paths:
            path = resolve_in_workspace(raw_path, self.workspace, protect_secrets=False)
            relative = str(path.relative_to(self.workspace))
            if relative in seen:
                continue
            seen.add(relative)
            if path.exists() and path.is_dir():
                raise NexusError(f"Checkpoint path is a directory: {relative}")
            if not path.exists():
                checkpoint.files.append(FileSnapshot(relative, False, None, 0, None))
                continue
            data = path.read_bytes()
            digest = _digest(data)
            blob_path = self.blobs / digest
            if not blob_path.exists():
                tmp = blob_path.with_suffix(".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, blob_path)
            checkpoint.files.append(FileSnapshot(relative, True, digest, len(data), digest))
        record = self._record_path(checkpoint.id)
        tmp = record.with_suffix(".tmp")
        tmp.write_text(json.dumps(checkpoint.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, record)
        return checkpoint

    def load(self, checkpoint_id: str) -> Checkpoint:
        path = self._record_path(checkpoint_id)
        if not path.exists():
            raise NexusError(f"Checkpoint not found: {checkpoint_id}")
        return Checkpoint.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def list(self, limit: int = 30) -> list[Checkpoint]:
        rows: list[Checkpoint] = []
        for path in sorted(self.records.glob("cp_*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                rows.append(Checkpoint.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except Exception:
                continue
            if len(rows) >= limit:
                break
        return rows

    def restore(self, checkpoint_id: str, *, force: bool = False) -> dict:
        checkpoint = self.load(checkpoint_id)
        if Path(checkpoint.workspace).resolve() != self.workspace:
            raise NexusError("Checkpoint belongs to a different workspace")
        restored: list[str] = []
        removed: list[str] = []
        for snapshot in checkpoint.files:
            target = resolve_in_workspace(snapshot.path, self.workspace, protect_secrets=False)
            if snapshot.existed:
                blob = self.blobs / str(snapshot.blob)
                if not blob.exists():
                    raise NexusError(f"Checkpoint blob missing for {snapshot.path}")
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".nexus-restore.tmp")
                shutil.copyfile(blob, tmp)
                os.replace(tmp, target)
                restored.append(snapshot.path)
            elif target.exists():
                if target.is_dir():
                    raise NexusError(f"Refusing to remove directory during undo: {snapshot.path}")
                target.unlink()
                removed.append(snapshot.path)
        return {"checkpointId": checkpoint.id, "restored": restored, "removed": removed, "force": force}
