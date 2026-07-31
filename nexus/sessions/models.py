from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from typing import Any
import uuid


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class SessionEvent:
    type: str
    data: dict[str, Any]
    timestamp: str = field(default_factory=_now)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SessionEvent":
        return cls(type=str(raw["type"]), data=dict(raw.get("data", {})), timestamp=str(raw.get("timestamp") or _now()))


@dataclass(slots=True)
class Session:
    task: str
    provider: str
    model: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "running"
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    parent_id: str | None = None
    checkpoint_ids: list[str] = field(default_factory=list)
    events: list[SessionEvent] = field(default_factory=list)

    def model_dump(self) -> dict[str, Any]:
        return asdict(self)

    def model_dump_json(self, indent: int | None = None) -> str:
        return json.dumps(self.model_dump(), indent=indent, ensure_ascii=False)

    @classmethod
    def model_validate_json(cls, payload: str) -> "Session":
        raw = json.loads(payload)
        if not isinstance(raw, dict):
            raise ValueError("session JSON root must be an object")
        events_raw = raw.get("events", [])
        if not isinstance(events_raw, list):
            raise ValueError("session events must be a list")
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:12]), task=str(raw["task"]),
            status=str(raw.get("status", "running")), provider=str(raw["provider"]), model=str(raw["model"]),
            created_at=str(raw.get("created_at") or _now()), updated_at=str(raw.get("updated_at") or raw.get("created_at") or _now()),
            parent_id=str(raw["parent_id"]) if raw.get("parent_id") else None,
            checkpoint_ids=[str(value) for value in raw.get("checkpoint_ids", [])],
            events=[SessionEvent.from_dict(event) for event in events_raw],
        )
