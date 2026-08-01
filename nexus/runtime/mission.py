from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Iterable
import uuid


MISSION_SCHEMA_VERSION = 1
_MISSION_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_TERMINAL_STATUSES = {"completed", "failed", "cancelled"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _clamp_percent(value: Any) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, number))


def _string(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


class MissionStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING = "waiting"
    BLOCKED = "blocked"
    RECOVERING = "recovering"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProviderHealth(StrEnum):
    UNCONFIGURED = "unconfigured"
    READY = "ready"
    ACTIVE = "active"
    DEGRADED = "degraded"
    AUTHENTICATION_REQUIRED = "authentication_required"
    QUOTA_LIMITED = "quota_limited"
    OFFLINE = "offline"
    QUARANTINED = "quarantined"
    UNSUPPORTED = "unsupported"


class MissionLedgerError(RuntimeError):
    """Raised when the append-only mission ledger cannot be trusted."""


@dataclass(slots=True, frozen=True)
class MissionEvent:
    mission_id: str
    sequence: int
    type: str
    data: dict[str, Any]
    timestamp: str
    previous_hash: str
    hash: str
    schema_version: int = MISSION_SCHEMA_VERSION
    event_id: str = field(default_factory=lambda: f"mev_{uuid.uuid4().hex[:16]}")

    @staticmethod
    def _hash_payload(
        *,
        mission_id: str,
        sequence: int,
        type_: str,
        data: dict[str, Any],
        timestamp: str,
        previous_hash: str,
        schema_version: int,
        event_id: str,
    ) -> str:
        payload = {
            "mission_id": mission_id,
            "sequence": sequence,
            "type": type_,
            "data": data,
            "timestamp": timestamp,
            "previous_hash": previous_hash,
            "schema_version": schema_version,
            "event_id": event_id,
        }
        return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()

    @classmethod
    def create(
        cls,
        *,
        mission_id: str,
        sequence: int,
        type_: str,
        data: dict[str, Any] | None = None,
        previous_hash: str = "",
        timestamp: str | None = None,
        event_id: str | None = None,
    ) -> "MissionEvent":
        mission_id = _string(mission_id)
        type_ = _string(type_)
        if not _MISSION_ID.fullmatch(mission_id):
            raise MissionLedgerError("Invalid mission ID")
        if sequence < 1:
            raise MissionLedgerError("Mission event sequence must be positive")
        if not type_:
            raise MissionLedgerError("Mission event type is required")
        timestamp = timestamp or _now()
        event_id = event_id or f"mev_{uuid.uuid4().hex[:16]}"
        payload = dict(data or {})
        digest = cls._hash_payload(
            mission_id=mission_id,
            sequence=sequence,
            type_=type_,
            data=payload,
            timestamp=timestamp,
            previous_hash=previous_hash,
            schema_version=MISSION_SCHEMA_VERSION,
            event_id=event_id,
        )
        return cls(
            mission_id=mission_id,
            sequence=sequence,
            type=type_,
            data=payload,
            timestamp=timestamp,
            previous_hash=previous_hash,
            hash=digest,
            event_id=event_id,
        )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "MissionEvent":
        try:
            event = cls(
                mission_id=str(raw["mission_id"]),
                sequence=int(raw["sequence"]),
                type=str(raw["type"]),
                data=dict(raw.get("data") or {}),
                timestamp=str(raw["timestamp"]),
                previous_hash=str(raw.get("previous_hash") or ""),
                hash=str(raw["hash"]),
                schema_version=int(raw.get("schema_version", MISSION_SCHEMA_VERSION)),
                event_id=str(raw["event_id"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise MissionLedgerError(f"Malformed mission event: {exc}") from exc
        if event.schema_version != MISSION_SCHEMA_VERSION:
            raise MissionLedgerError(
                f"Unsupported mission event schema {event.schema_version}; expected {MISSION_SCHEMA_VERSION}"
            )
        expected = cls._hash_payload(
            mission_id=event.mission_id,
            sequence=event.sequence,
            type_=event.type,
            data=event.data,
            timestamp=event.timestamp,
            previous_hash=event.previous_hash,
            schema_version=event.schema_version,
            event_id=event.event_id,
        )
        if expected != event.hash:
            raise MissionLedgerError(f"Mission event hash mismatch at sequence {event.sequence}")
        return event

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MissionState:
    mission_id: str = ""
    session_id: str = ""
    task_id: str = ""
    task: str = ""
    mode: str = "agent"
    status: MissionStatus = MissionStatus.CREATED
    phase: str = "INTAKE"
    provider: str = ""
    model: str = ""
    provider_health: ProviderHealth = ProviderHealth.UNCONFIGURED
    agent: str = "orchestrator"
    workspace: str = ""
    permission_mode: str = "balanced"
    progress_percent: int = 0
    focus_id: str = ""
    focus: str = ""
    contract: dict[str, Any] = field(default_factory=dict)
    strategy: dict[str, Any] = field(default_factory=dict)
    workflow: dict[str, Any] = field(default_factory=dict)
    world_model: dict[str, Any] = field(default_factory=dict)
    team: dict[str, Any] = field(default_factory=dict)
    mission_budget: dict[str, Any] = field(default_factory=dict)
    scope_assessment: dict[str, Any] = field(default_factory=dict)
    mission_approval: dict[str, Any] = field(default_factory=dict)
    plan: dict[str, Any] = field(default_factory=dict)
    work_graph: list[dict[str, Any]] = field(default_factory=list)
    active_action: dict[str, Any] | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    tool_runs: list[dict[str, Any]] = field(default_factory=list)
    blockers: list[dict[str, Any]] = field(default_factory=list)
    recovery: dict[str, Any] = field(default_factory=dict)
    report: dict[str, Any] = field(default_factory=dict)
    activity: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    completed_at: str = ""
    revision: int = 0
    event_count: int = 0
    last_event_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": MISSION_SCHEMA_VERSION,
            "missionId": self.mission_id,
            "sessionId": self.session_id,
            "taskId": self.task_id,
            "task": self.task,
            "mode": self.mode,
            "status": self.status.value,
            "phase": self.phase,
            "provider": self.provider,
            "model": self.model,
            "providerHealth": self.provider_health.value,
            "agent": self.agent,
            "workspace": self.workspace,
            "permissionMode": self.permission_mode,
            "progressPercent": self.progress_percent,
            "focusId": self.focus_id,
            "focus": self.focus,
            "contract": dict(self.contract),
            "strategy": dict(self.strategy),
            "workflow": dict(self.workflow),
            "worldModel": dict(self.world_model),
            "team": dict(self.team),
            "missionBudget": dict(self.mission_budget),
            "scopeAssessment": dict(self.scope_assessment),
            "missionApproval": dict(self.mission_approval),
            "plan": dict(self.plan),
            "workGraph": [dict(item) for item in self.work_graph],
            "activeAction": dict(self.active_action) if self.active_action else None,
            "evidence": [dict(item) for item in self.evidence],
            "toolRuns": [dict(item) for item in self.tool_runs],
            "blockers": [dict(item) for item in self.blockers],
            "recovery": dict(self.recovery),
            "report": dict(self.report),
            "activity": [dict(item) for item in self.activity],
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "completedAt": self.completed_at,
            "revision": self.revision,
            "eventCount": self.event_count,
            "lastEventHash": self.last_event_hash,
        }

    def summary(self) -> dict[str, Any]:
        return {
            "missionId": self.mission_id,
            "sessionId": self.session_id,
            "taskId": self.task_id,
            "task": self.task,
            "status": self.status.value,
            "phase": self.phase,
            "provider": self.provider,
            "model": self.model,
            "providerHealth": self.provider_health.value,
            "agent": self.agent,
            "progressPercent": self.progress_percent,
            "focusId": self.focus_id,
            "focus": self.focus,
            "budgetUtilisation": self.mission_budget.get("utilisation", 0.0),
            "updatedAt": self.updated_at,
            "eventCount": self.event_count,
        }

    def to_ui_dict(self) -> dict[str, Any]:
        """Return the compact canonical snapshot consumed by the native UI.

        Mission ledgers retain the full contract, evidence, recovery, tool, and
        activity history. The control surface only needs current operational
        state. Keeping this payload compact prevents long-running missions from
        rebroadcasting their entire history after every durable event.
        """

        return {
            "schemaVersion": MISSION_SCHEMA_VERSION,
            "missionId": self.mission_id,
            "sessionId": self.session_id,
            "taskId": self.task_id,
            "task": self.task,
            "mode": self.mode,
            "status": self.status.value,
            "phase": self.phase,
            "provider": self.provider,
            "model": self.model,
            "providerHealth": self.provider_health.value,
            "agent": self.agent,
            "workspace": self.workspace,
            "permissionMode": self.permission_mode,
            "progressPercent": self.progress_percent,
            "focusId": self.focus_id,
            "focus": self.focus,
            "strategy": dict(self.strategy),
            "workflow": dict(self.workflow),
            "worldModel": dict(self.world_model),
            "team": dict(self.team),
            "missionBudget": dict(self.mission_budget),
            "scopeAssessment": dict(self.scope_assessment),
            "missionApproval": dict(self.mission_approval),
            "workGraph": [dict(item) for item in self.work_graph],
            "activeAction": dict(self.active_action) if self.active_action else None,
            "blockerCount": len(self.blockers),
            "evidenceCount": len(self.evidence),
            "toolRunCount": len(self.tool_runs),
            "recoveryActive": bool(self.recovery),
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "completedAt": self.completed_at,
            "revision": self.revision,
            "eventCount": self.event_count,
        }


def _work_graph_from_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    graph: list[dict[str, Any]] = []
    workstreams = plan.get("workstreams")
    if isinstance(workstreams, list):
        for index, raw in enumerate(workstreams, 1):
            if isinstance(raw, str):
                raw = {"title": raw, "objective": raw}
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            item.setdefault("id", f"W{index:02d}")
            item.setdefault("status", "pending")
            graph.append(item)
    if graph:
        return graph
    for index, step in enumerate(_list(plan.get("steps")), 1):
        graph.append({
            "id": f"W{index:02d}",
            "title": _string(step),
            "objective": _string(step),
            "dependencies": [f"W{index - 1:02d}"] if index > 1 else [],
            "status": "pending",
        })
    return graph


def _provider_health_from_failure(category: str) -> ProviderHealth:
    category = category.lower()
    if category in {"authentication", "credential_missing"}:
        return ProviderHealth.AUTHENTICATION_REQUIRED
    if category == "quota":
        return ProviderHealth.QUOTA_LIMITED
    if category in {"unsupported", "platform"}:
        return ProviderHealth.UNSUPPORTED
    if category in {"offline", "network", "timeout"}:
        return ProviderHealth.OFFLINE
    if category == "quarantined":
        return ProviderHealth.QUARANTINED
    return ProviderHealth.DEGRADED


def reduce_mission(state: MissionState, event: MissionEvent) -> MissionState:
    """Apply one validated event to the canonical mission state.

    The reducer is intentionally deterministic and side-effect free apart from
    mutating the supplied state object. Replaying the same event stream produces
    byte-for-byte equivalent state payloads.
    """

    if state.event_count and event.sequence != state.event_count + 1:
        raise MissionLedgerError(
            f"Mission sequence gap: expected {state.event_count + 1}, got {event.sequence}"
        )
    if not state.event_count and event.sequence != 1:
        raise MissionLedgerError(f"Mission ledger must begin at sequence 1, got {event.sequence}")
    if state.last_event_hash != event.previous_hash:
        raise MissionLedgerError(
            f"Mission hash chain mismatch at sequence {event.sequence}"
        )

    data = event.data
    event_type = event.type

    if event_type == "mission.created":
        if state.event_count:
            raise MissionLedgerError("mission.created may only appear once")
        state.mission_id = event.mission_id
        state.session_id = _string(data.get("sessionId"))
        state.task_id = _string(data.get("taskId")) or event.mission_id
        state.task = _string(data.get("task"))
        state.mode = _string(data.get("mode")) or "agent"
        state.provider = _string(data.get("provider"))
        state.model = _string(data.get("model"))
        state.agent = _string(data.get("agent")) or "orchestrator"
        state.workspace = _string(data.get("workspace"))
        state.permission_mode = _string(data.get("permissionMode")) or "balanced"
        state.provider_health = (
            ProviderHealth.READY if state.provider == "mock" else ProviderHealth.ACTIVE
        )
        state.status = MissionStatus.CREATED
        state.phase = "INTAKE"
        state.created_at = event.timestamp
    elif not state.mission_id:
        raise MissionLedgerError("Mission ledger does not begin with mission.created")

    if event_type in {"message.accepted", "agent.started", "bridge.started", "model.request.started"}:
        state.status = MissionStatus.RUNNING
    if event_type == "mission.scope.assessed":
        state.scope_assessment = dict(data)
    elif event_type == "mission.approval.requested":
        state.status = MissionStatus.WAITING
        state.phase = "MISSION_APPROVAL"
        state.mission_approval = {**dict(data), "status": "pending"}
        state.blockers.append({
            "kind": "mission_approval",
            "approvalId": _string(data.get("approvalId")),
            "risk": _string(data.get("risk")),
            "detail": _string(data.get("summary")),
            "timestamp": event.timestamp,
        })
        state.blockers = state.blockers[-100:]
    elif event_type == "mission.approval.resolved":
        accepted = bool(data.get("accepted"))
        state.mission_approval = {**state.mission_approval, **dict(data), "status": "approved" if accepted else "denied"}
        state.permission_mode = _string(data.get("permissionMode")) or state.permission_mode
        state.blockers = [
            item for item in state.blockers
            if not (item.get("kind") == "mission_approval" and item.get("approvalId") == data.get("approvalId"))
        ]
        if accepted:
            state.status = MissionStatus.RUNNING
            state.phase = "ORIENT"
    elif event_type == "mission.approval.expired":
        state.mission_approval = {**state.mission_approval, **dict(data), "status": "expired"}
        state.blockers = [
            item for item in state.blockers
            if not (item.get("kind") == "mission_approval" and item.get("approvalId") == data.get("approvalId"))
        ]
    elif event_type == "mission.approval.skipped":
        state.mission_approval = {**dict(data), "status": "not_required"}
        state.permission_mode = _string(data.get("permissionMode")) or state.permission_mode
    if event_type == "task.classified":
        state.agent = _string(data.get("agent")) or state.agent
        if isinstance(data.get("strategy"), dict):
            state.strategy = dict(data["strategy"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
    elif event_type == "contract.created":
        state.contract = dict(data)
        state.permission_mode = _string(data.get("permissionMode")) or state.permission_mode
    elif event_type == "plan.created":
        raw_plan = data.get("plan") if isinstance(data.get("plan"), dict) else data
        state.plan = dict(raw_plan)
        state.work_graph = _work_graph_from_plan(state.plan)
        state.phase = "DECOMPOSE"
    elif event_type == "workflow.initialized":
        if isinstance(data.get("strategy"), dict):
            state.strategy = dict(data["strategy"])
        if isinstance(data.get("workflow"), dict):
            state.workflow = dict(data["workflow"])
            nodes = state.workflow.get("nodes")
            if isinstance(nodes, list):
                state.work_graph = [dict(item) for item in nodes if isinstance(item, dict)]
        if isinstance(data.get("worldModel"), dict):
            state.world_model = dict(data["worldModel"])
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.phase = "DECOMPOSE"
    elif event_type == "agent.assigned":
        agent_id = _string(data.get("agent"))
        work_item = _string(data.get("workItem"))
        state.agent = agent_id or state.agent
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        else:
            assignments = dict(state.team.get("assignments") or {})
            if agent_id and work_item:
                assignments[agent_id] = work_item
            state.team = {**state.team, "assignments": assignments, "activeAgent": agent_id, "updatedAt": event.timestamp}
        if isinstance(data.get("workflow"), dict):
            state.workflow = dict(data["workflow"])
    elif event_type == "agent.handoff":
        target = _string(data.get("toAgent"))
        state.agent = target or state.agent
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("workflow"), dict):
            state.workflow = dict(data["workflow"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.activity.append({
            "type": "agent_handoff",
            "workItem": _string(data.get("workItem")),
            "fromAgent": _string(data.get("fromAgent")),
            "toAgent": target,
            "detail": _string(data.get("reason")),
            "timestamp": event.timestamp,
        })
        state.activity = state.activity[-300:]
    elif event_type == "world.observed":
        if isinstance(data.get("worldModel"), dict):
            state.world_model = dict(data["worldModel"])
    elif event_type == "brain.initialized":
        snapshot = data.get("snapshot") if isinstance(data.get("snapshot"), dict) else {}
        if isinstance(snapshot.get("workGraph"), list):
            state.work_graph = [dict(item) for item in snapshot["workGraph"] if isinstance(item, dict)]
        state.progress_percent = _clamp_percent(data.get("progressPercent", snapshot.get("progressPercent")))
        state.phase = _string(snapshot.get("phase")) or "ORIENT"
    elif event_type == "brain.cycle.started":
        state.status = MissionStatus.RUNNING
        state.phase = _string(data.get("phase")) or state.phase
        state.focus_id = _string(data.get("focusId")) or state.focus_id
        state.focus = _string(data.get("focus")) or state.focus
        state.progress_percent = _clamp_percent(data.get("progressPercent"))
    elif event_type == "brain.focus":
        state.focus_id = _string(data.get("focusId"))
        state.focus = _string(data.get("focus"))
        state.progress_percent = max(state.progress_percent, _clamp_percent(data.get("progressPercent")))
    elif event_type in {"brain.progress", "brain.observation", "brain.reflection"}:
        state.progress_percent = max(state.progress_percent, _clamp_percent(data.get("progressPercent")))
        state.focus_id = _string(data.get("focusId")) or state.focus_id
        if isinstance(data.get("workGraph"), list):
            state.work_graph = [dict(item) for item in data["workGraph"] if isinstance(item, dict)]
        if isinstance(data.get("workflow"), dict):
            state.workflow = dict(data["workflow"])
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
    elif event_type == "agent.capability.blocked":
        state.blockers.append({
            "kind": "specialist_capability",
            "agent": _string(data.get("agent")),
            "tool": _string(data.get("tool")),
            "detail": _string(data.get("detail")),
            "timestamp": event.timestamp,
        })
        state.blockers = state.blockers[-100:]
        state.status = MissionStatus.BLOCKED
        state.phase = "CONTROL"
    elif event_type == "mission.budget.exceeded":
        if isinstance(data.get("budget"), dict):
            state.mission_budget = dict(data["budget"])
        state.blockers.append({
            "kind": "mission_budget",
            "metric": _string(data.get("metric")),
            "detail": f"used={data.get('used')} limit={data.get('limit')}",
            "timestamp": event.timestamp,
        })
        state.blockers = state.blockers[-100:]
    elif event_type == "phase.changed":
        state.phase = _string(data.get("phase")) or state.phase
    elif event_type == "tool.started":
        state.status = MissionStatus.RUNNING
        state.phase = "ACT"
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.active_action = {
            "tool": _string(data.get("name")),
            "arguments": dict(data.get("arguments") or {}),
            "summary": _string(data.get("summary")),
            "focusId": _string(data.get("focusId")) or state.focus_id,
            "startedAt": event.timestamp,
        }
    elif event_type == "tool.completed":
        record = {
            "tool": _string(data.get("name")),
            "arguments": dict(data.get("arguments") or {}),
            "ok": bool(data.get("ok")),
            "output": _string(data.get("output"))[:4_000],
            "metadata": dict(data.get("metadata") or {}),
            "completedAt": event.timestamp,
        }
        state.tool_runs.append(record)
        state.tool_runs = state.tool_runs[-200:]
        state.active_action = None
        if record["ok"]:
            state.evidence.append({
                "kind": "tool_result",
                "source": record["tool"],
                "ok": True,
                "detail": record["output"][:500],
                "timestamp": event.timestamp,
            })
            state.evidence = state.evidence[-300:]
        else:
            state.blockers.append({
                "kind": "tool",
                "source": record["tool"],
                "detail": record["output"][:500],
                "timestamp": event.timestamp,
            })
            state.blockers = state.blockers[-100:]
    elif event_type == "permission.requested":
        state.status = MissionStatus.WAITING
        state.phase = "WAITING_APPROVAL"
        state.blockers.append({
            "kind": "permission",
            "approvalId": _string(data.get("approvalId")),
            "tool": _string(data.get("tool")),
            "risk": _string(data.get("risk")),
            "detail": _string(data.get("summary")),
            "timestamp": event.timestamp,
        })
    elif event_type == "permission.resolved":
        state.status = MissionStatus.RUNNING
        state.blockers = [
            item for item in state.blockers
            if not (item.get("kind") == "permission" and item.get("approvalId") == data.get("approvalId"))
        ]
    elif event_type == "permission.expired":
        state.blockers = [
            item for item in state.blockers
            if not (item.get("kind") == "permission" and item.get("approvalId") == data.get("approvalId"))
        ]
    elif event_type == "verification.completed":
        raw_evidence = data.get("evidence")
        if isinstance(raw_evidence, list):
            state.evidence = [dict(item) for item in raw_evidence if isinstance(item, dict)][-300:]
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.phase = "VERIFY"
        state.progress_percent = max(state.progress_percent, 90)
    elif event_type == "brain.completed":
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.phase = "REPORT"
        state.progress_percent = max(state.progress_percent, _clamp_percent(data.get("progressPercent")))
    elif event_type == "report.ready":
        state.report = dict(data)
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
        state.phase = "REPORT"
        state.progress_percent = max(state.progress_percent, 95)
    elif event_type in {"provider.selected", "provider.route.selected"}:
        state.provider = _string(data.get("provider")) or state.provider
        state.model = _string(data.get("model")) or state.model
        health = data.get("health") if isinstance(data.get("health"), dict) else {}
        health_state = _string(health.get("state"))
        try:
            state.provider_health = ProviderHealth(health_state) if health_state else ProviderHealth.ACTIVE
        except ValueError:
            state.provider_health = ProviderHealth.ACTIVE
        if event_type == "provider.route.selected":
            state.activity.append({
                "type": "provider_route",
                "provider": state.provider,
                "model": state.model,
                "fallbackUsed": bool(data.get("fallbackUsed")),
                "timestamp": event.timestamp,
            })
            state.activity = state.activity[-300:]
    elif event_type == "model.selected":
        state.provider = _string(data.get("provider")) or state.provider
        state.model = _string(data.get("model")) or state.model
    elif event_type == "provider.tested":
        state.provider_health = ProviderHealth.READY if bool(data.get("ok")) else ProviderHealth.DEGRADED
    elif event_type == "provider.failed":
        state.provider_health = _provider_health_from_failure(_string(data.get("category")))
        state.status = MissionStatus.BLOCKED
        state.blockers.append({
            "kind": "provider",
            "category": _string(data.get("category")),
            "provider": _string(data.get("provider")) or state.provider,
            "model": _string(data.get("model")) or state.model,
            "detail": _string(data.get("message")),
            "retryable": bool(data.get("retryable")),
            "timestamp": event.timestamp,
        })
    elif event_type == "recovery.started":
        state.status = MissionStatus.RECOVERING
        state.phase = "RECOVER"
        state.recovery = dict(data)
    elif event_type == "plan.revised":
        state.recovery = {**state.recovery, "planRevised": True, "updatedAt": event.timestamp}
        if isinstance(data.get("workflow"), dict):
            state.workflow = dict(data["workflow"])
        if isinstance(data.get("team"), dict):
            state.team = dict(data["team"])
        if isinstance(data.get("missionBudget"), dict):
            state.mission_budget = dict(data["missionBudget"])
    elif event_type == "task.completed":
        state.status = MissionStatus.COMPLETED
        state.phase = "DONE"
        state.progress_percent = 100
        state.completed_at = event.timestamp
        state.active_action = None
    elif event_type == "task.failed":
        state.status = MissionStatus.FAILED
        state.phase = "FAILED"
        state.completed_at = event.timestamp
        state.active_action = None
        state.blockers.append({
            "kind": _string(data.get("category")) or "task",
            "detail": _string(data.get("message")),
            "timestamp": event.timestamp,
        })
    elif event_type == "task.cancelled":
        state.status = MissionStatus.CANCELLED
        state.phase = "CANCELLED"
        state.completed_at = event.timestamp
        state.active_action = None
    elif event_type == "mission.paused":
        state.status = MissionStatus.PAUSED
    elif event_type == "mission.resumed":
        state.status = MissionStatus.RUNNING

    if event_type not in {"model.delta"}:
        state.activity.append({
            "sequence": event.sequence,
            "type": event.type,
            "timestamp": event.timestamp,
            "data": dict(data),
        })
        state.activity = state.activity[-240:]

    state.updated_at = event.timestamp
    state.event_count = event.sequence
    state.revision = event.sequence
    state.last_event_hash = event.hash
    return state


def replay_mission(events: Iterable[MissionEvent]) -> MissionState:
    state = MissionState()
    for event in events:
        reduce_mission(state, event)
    if not state.mission_id:
        raise MissionLedgerError("Mission ledger is empty")
    return state


class MissionStore:
    """Append-only, hash-chained mission event store.

    A mission is persisted as JSON Lines. State is always reconstructed through
    the reducer; snapshots are never treated as authoritative. This keeps crash
    recovery, provider switching, UI rendering, and tests on one canonical model.
    """

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cache: dict[str, MissionState] = {}

    def _path(self, mission_id: str) -> Path:
        if not _MISSION_ID.fullmatch(mission_id):
            raise MissionLedgerError("Invalid mission ID")
        return self.directory / f"{mission_id}.jsonl"

    def exists(self, mission_id: str) -> bool:
        return self._path(mission_id).exists()

    def create(
        self,
        *,
        mission_id: str,
        session_id: str,
        task_id: str,
        task: str,
        provider: str,
        model: str,
        agent: str,
        workspace: str,
        permission_mode: str,
        mode: str = "agent",
    ) -> MissionState:
        with self._lock:
            if self.exists(mission_id):
                return self.state(mission_id)
            event = MissionEvent.create(
                mission_id=mission_id,
                sequence=1,
                type_="mission.created",
                data={
                    "sessionId": session_id,
                    "taskId": task_id,
                    "task": task,
                    "provider": provider,
                    "model": model,
                    "agent": agent,
                    "workspace": workspace,
                    "permissionMode": permission_mode,
                    "mode": mode,
                },
            )
            self._append_line(event)
            state = replay_mission([event])
            self._cache[mission_id] = state
            return state

    def _append_line(self, event: MissionEvent) -> None:
        path = self._path(event.mission_id)
        encoded = _canonical_json(event.to_dict()) + "\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def events(self, mission_id: str) -> list[MissionEvent]:
        path = self._path(mission_id)
        if not path.exists():
            raise MissionLedgerError(f"Mission not found: {mission_id}")
        events: list[MissionEvent] = []
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                    if not isinstance(raw, dict):
                        raise MissionLedgerError("event root must be an object")
                    event = MissionEvent.from_dict(raw)
                except (json.JSONDecodeError, MissionLedgerError) as exc:
                    raise MissionLedgerError(
                        f"Mission {mission_id} ledger is unreadable at line {line_number}: {exc}"
                    ) from exc
                events.append(event)
        # Full replay validates sequence and hash-chain continuity.
        replay_mission(events)
        return events

    def state(self, mission_id: str, *, refresh: bool = False) -> MissionState:
        with self._lock:
            if not refresh and mission_id in self._cache:
                return self._cache[mission_id]
            state = replay_mission(self.events(mission_id))
            self._cache[mission_id] = state
            return state

    def append(self, mission_id: str, type_: str, data: dict[str, Any] | None = None) -> MissionState:
        with self._lock:
            state = self.state(mission_id)
            event = MissionEvent.create(
                mission_id=mission_id,
                sequence=state.event_count + 1,
                type_=type_,
                data=data,
                previous_hash=state.last_event_hash,
            )
            self._append_line(event)
            reduce_mission(state, event)
            self._cache[mission_id] = state
            return state

    def list_states(self, limit: int = 50) -> list[MissionState]:
        rows: list[MissionState] = []
        paths = sorted(
            self.directory.glob("*.jsonl"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for path in paths[: max(1, limit)]:
            try:
                rows.append(self.state(path.stem, refresh=True))
            except MissionLedgerError:
                continue
        return rows
