from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import itertools
from typing import Any

from nexus.build_info import PROTOCOL_VERSION


@dataclass(slots=True)
class RPCError(Exception):
    code: int
    message: str
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data:
            payload["data"] = self.data
        return payload


class EventFactory:
    def __init__(self) -> None:
        self._counter = itertools.count(1)

    def create(
        self,
        event_type: str,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "event_id": f"evt_{next(self._counter):08d}",
            "type": event_type,
            "session_id": session_id,
            "task_id": task_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data or {},
        }


def response(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error_response(request_id: Any, error: RPCError) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": error.to_dict()}


def event_notification(event: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "method": "event", "params": event}
