from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import os
import re
import uuid

from nexus.sessions.models import Session, SessionEvent
from nexus.exceptions import SessionError


_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class SessionManager:
    def __init__(self, directory: Path):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        if not _SESSION_ID.fullmatch(session_id):
            raise SessionError("Invalid session ID")
        return self.directory / f"{session_id}.json"

    def save(self, session: Session) -> Path:
        session.updated_at = _now()
        path = self._path(session.id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(session.model_dump_json(indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return path

    def load(self, session_id: str) -> Session:
        path = self._path(session_id)
        if not path.exists():
            raise SessionError(f"Session not found: {session_id}")
        try:
            return Session.model_validate_json(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise SessionError(f"Session {session_id} is unreadable. Run /repair to quarantine it: {exc}") from exc

    def resume(self, session_id: str) -> Session:
        session = self.load(session_id)
        session.status = "running"
        session.events.append(SessionEvent(type="session_resumed", data={"session_id": session.id}))
        self.save(session)
        return session

    def fork(self, session_id: str, *, task: str | None = None) -> Session:
        parent = self.load(session_id)
        child = Session(
            id=uuid.uuid4().hex[:12], task=task or parent.task,
            provider=parent.provider, model=parent.model, parent_id=parent.id,
            checkpoint_ids=list(parent.checkpoint_ids),
            events=list(parent.events) + [SessionEvent(type="session_forked", data={"parent_id": parent.id})],
        )
        self.save(child)
        return child

    def scan_issues(self) -> list[dict[str, str]]:
        issues: list[dict[str, str]] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                Session.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception as exc:
                issues.append({"path": str(path), "error": str(exc)})
        return issues

    def quarantine_corrupt(self) -> list[Path]:
        quarantine = self.directory / "corrupt"
        moved: list[Path] = []
        for issue in self.scan_issues():
            source = Path(issue["path"])
            quarantine.mkdir(parents=True, exist_ok=True)
            destination = quarantine / f"{source.stem}-{_stamp()}.bad.json"
            try:
                os.replace(source, destination)
                moved.append(destination)
            except OSError:
                continue
        return moved

    def list(self):
        rows = []
        for path in sorted(self.directory.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                rows.append(Session.model_validate_json(path.read_text(encoding="utf-8")))
            except Exception:
                continue
        return rows

    def append(self, session: Session, type_: str, data: dict) -> None:
        session.events.append(SessionEvent(type=type_, data=data))
        checkpoint_id = data.get("checkpoint_id") or data.get("checkpointId")
        if checkpoint_id and checkpoint_id not in session.checkpoint_ids:
            session.checkpoint_ids.append(str(checkpoint_id))
        self.save(session)
