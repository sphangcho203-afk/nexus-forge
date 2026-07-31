from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from nexus.agents import AgentManifest, get_manifest
from nexus.runtime.workflow import DurableWorkflow, NodeStatus, WorkflowNode


TEAM_PROTOCOL = "NEXUS_AGENT_TEAM_V1"


class AssignmentStatus(StrEnum):
    PLANNED = "planned"
    READY = "ready"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TeamConflict(RuntimeError):
    pass


@dataclass(slots=True)
class TeamAssignment:
    node_id: str
    agent: str
    objective: str
    write_scopes: tuple[str, ...] = ()
    permission_scopes: tuple[str, ...] = ()
    status: AssignmentStatus = AssignmentStatus.PLANNED
    started_at: str = ""
    completed_at: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    last_error: str = ""

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["write_scopes"] = list(self.write_scopes)
        value["permission_scopes"] = list(self.permission_scopes)
        value["status"] = self.status.value
        return value


@dataclass(slots=True, frozen=True)
class HandoffRecord:
    node_id: str
    from_agent: str
    to_agent: str
    reason: str
    evidence_ids: tuple[str, ...]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["evidence_ids"] = list(self.evidence_ids)
        return value


class AgentTeamCoordinator:
    """Deterministic specialist assignment and handoff state.

    The coordinator does not grant tool permissions. It records which specialist
    owns each workstream, enforces bounded concurrency, and provides a durable
    handoff trail. The workflow engine remains authoritative for dependency and
    write-scope locking.
    """

    def __init__(self, *, max_parallel: int = 2) -> None:
        self.max_parallel = max(1, int(max_parallel))
        self.assignments: dict[str, TeamAssignment] = {}
        self.handoffs: list[HandoffRecord] = []
        self.revision = 0

    @classmethod
    def from_workflow(cls, workflow: DurableWorkflow, *, max_parallel: int = 2) -> "AgentTeamCoordinator":
        team = cls(max_parallel=max_parallel)
        for node in workflow.snapshot.nodes:
            team.register(node)
        return team

    def register(self, node: WorkflowNode) -> TeamAssignment:
        if node.id in self.assignments:
            return self.assignments[node.id]
        manifest = get_manifest(node.owner)
        assignment = TeamAssignment(
            node_id=node.id,
            agent=manifest.id,
            objective=node.objective,
            write_scopes=node.write_scopes,
            permission_scopes=manifest.permission_scopes,
            status=AssignmentStatus.READY if node.status is NodeStatus.READY else AssignmentStatus.PLANNED,
        )
        self.assignments[node.id] = assignment
        self.revision += 1
        return assignment

    def _running(self) -> list[TeamAssignment]:
        return [item for item in self.assignments.values() if item.status is AssignmentStatus.RUNNING]

    def _agent_running_count(self, agent: str) -> int:
        return sum(item.agent == agent for item in self._running())

    def start(self, node_id: str, *, agent: str | None = None) -> TeamAssignment:
        assignment = self.get(node_id)
        selected = get_manifest(agent or assignment.agent)
        if len(self._running()) >= self.max_parallel:
            raise TeamConflict(f"Team concurrency limit reached ({self.max_parallel})")
        if self._agent_running_count(selected.id) >= max(1, selected.max_parallel):
            raise TeamConflict(f"Agent {selected.id} reached its concurrency limit")
        assignment.agent = selected.id
        assignment.permission_scopes = selected.permission_scopes
        assignment.status = AssignmentStatus.RUNNING
        assignment.started_at = datetime.now(timezone.utc).isoformat()
        assignment.completed_at = ""
        assignment.last_error = ""
        self.revision += 1
        return assignment

    def complete(self, node_id: str, *, evidence_ids: list[str] | None = None) -> TeamAssignment:
        assignment = self.get(node_id)
        assignment.status = AssignmentStatus.COMPLETED
        assignment.evidence_ids = list(dict.fromkeys(evidence_ids or assignment.evidence_ids))
        assignment.completed_at = datetime.now(timezone.utc).isoformat()
        self.revision += 1
        return assignment

    def fail(self, node_id: str, error: str, *, retryable: bool = True) -> TeamAssignment:
        assignment = self.get(node_id)
        assignment.status = AssignmentStatus.READY if retryable else AssignmentStatus.FAILED
        assignment.last_error = str(error)[:1000]
        assignment.completed_at = datetime.now(timezone.utc).isoformat()
        self.revision += 1
        return assignment

    def handoff(
        self,
        node_id: str,
        *,
        to_agent: str,
        reason: str,
        evidence_ids: list[str] | None = None,
    ) -> HandoffRecord:
        assignment = self.get(node_id)
        target = get_manifest(to_agent)
        source = assignment.agent
        if target.id == source:
            raise TeamConflict("A handoff must change the assigned specialist")
        record = HandoffRecord(
            node_id=node_id,
            from_agent=source,
            to_agent=target.id,
            reason=" ".join(str(reason).split())[:1000],
            evidence_ids=tuple(dict.fromkeys(evidence_ids or assignment.evidence_ids)),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        assignment.agent = target.id
        assignment.permission_scopes = target.permission_scopes
        assignment.status = AssignmentStatus.READY
        assignment.started_at = ""
        assignment.completed_at = ""
        self.handoffs.append(record)
        self.revision += 1
        return record

    def sync_workflow(self, workflow: DurableWorkflow) -> None:
        for node in workflow.snapshot.nodes:
            assignment = self.register(node)
            if node.status is NodeStatus.READY and assignment.status is AssignmentStatus.PLANNED:
                assignment.status = AssignmentStatus.READY
            elif node.status in {NodeStatus.COMPLETED, NodeStatus.VERIFIED, NodeStatus.SKIPPED}:
                assignment.status = AssignmentStatus.COMPLETED
                assignment.evidence_ids = list(dict.fromkeys(node.evidence_ids))
            elif node.status is NodeStatus.FAILED:
                assignment.status = AssignmentStatus.FAILED
                assignment.last_error = node.last_error
            elif node.status is NodeStatus.CANCELLED:
                assignment.status = AssignmentStatus.CANCELLED
        self.revision += 1

    def get(self, node_id: str) -> TeamAssignment:
        try:
            return self.assignments[node_id]
        except KeyError as exc:
            raise TeamConflict(f"Unknown team assignment: {node_id}") from exc

    def roster(self) -> list[dict[str, Any]]:
        seen: set[str] = set()
        rows: list[dict[str, Any]] = []
        for assignment in self.assignments.values():
            if assignment.agent in seen:
                continue
            seen.add(assignment.agent)
            manifest: AgentManifest = get_manifest(assignment.agent)
            rows.append(manifest.to_dict())
        return sorted(rows, key=lambda item: str(item["id"]))

    def snapshot(self) -> dict[str, Any]:
        return {
            "protocol": TEAM_PROTOCOL,
            "revision": self.revision,
            "maxParallel": self.max_parallel,
            "running": len(self._running()),
            "assignments": [self.assignments[key].to_dict() for key in sorted(self.assignments)],
            "handoffs": [item.to_dict() for item in self.handoffs[-50:]],
            "roster": self.roster(),
        }
