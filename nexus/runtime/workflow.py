from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
import json
from typing import Any


class NodeStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    VERIFIED = "verified"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


@dataclass(slots=True)
class WorkflowNode:
    id: str
    title: str
    objective: str
    owner: str = "orchestrator"
    dependencies: tuple[str, ...] = ()
    done_when: tuple[str, ...] = ()
    write_scopes: tuple[str, ...] = ()
    status: NodeStatus = NodeStatus.PENDING
    attempts: int = 0
    max_attempts: int = 3
    evidence_ids: list[str] = field(default_factory=list)
    last_error: str = ""
    assigned_agent: str = ""

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["dependencies"] = list(self.dependencies)
        value["done_when"] = list(self.done_when)
        value["write_scopes"] = list(self.write_scopes)
        value["status"] = self.status.value
        return value


@dataclass(slots=True)
class WorkflowSnapshot:
    nodes: list[WorkflowNode]
    revision: int = 0
    active_agents: dict[str, str] = field(default_factory=dict)
    write_locks: dict[str, str] = field(default_factory=dict)
    completed: bool = False
    blocked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": "NEXUS_DURABLE_WORKFLOW_V1",
            "revision": self.revision,
            "nodes": [node.to_dict() for node in self.nodes],
            "activeAgents": dict(self.active_agents),
            "writeLocks": dict(self.write_locks),
            "completed": self.completed,
            "blocked": self.blocked,
        }


class WorkflowConflict(RuntimeError):
    pass


class DurableWorkflow:
    """Dependency-aware workflow state with deterministic scheduling and write locks."""

    def __init__(self, nodes: list[WorkflowNode], *, concurrency: int = 2) -> None:
        self.snapshot = WorkflowSnapshot(nodes=nodes)
        self.concurrency = max(1, int(concurrency))
        self._normalise()

    @classmethod
    def from_snapshot(cls, payload: dict[str, Any], *, concurrency: int = 2) -> "DurableWorkflow":
        if str(payload.get("protocol") or "NEXUS_DURABLE_WORKFLOW_V1") != "NEXUS_DURABLE_WORKFLOW_V1":
            raise WorkflowConflict("Unsupported workflow snapshot protocol")
        rows = payload.get("nodes")
        if not isinstance(rows, list):
            raise WorkflowConflict("Workflow snapshot nodes must be a list")
        nodes: list[WorkflowNode] = []
        for raw in rows:
            if not isinstance(raw, dict):
                raise WorkflowConflict("Workflow snapshot contains an invalid node")
            try:
                status = NodeStatus(str(raw.get("status") or NodeStatus.PENDING.value))
            except ValueError as exc:
                raise WorkflowConflict(f"Invalid workflow node status: {raw.get('status')}") from exc
            nodes.append(WorkflowNode(
                id=str(raw.get("id") or ""),
                title=str(raw.get("title") or raw.get("id") or ""),
                objective=str(raw.get("objective") or raw.get("title") or ""),
                owner=str(raw.get("owner") or "orchestrator"),
                dependencies=tuple(str(item) for item in raw.get("dependencies", []) if str(item)),
                done_when=tuple(str(item) for item in raw.get("done_when", raw.get("doneWhen", [])) if str(item)),
                write_scopes=tuple(str(item) for item in raw.get("write_scopes", raw.get("writeScopes", [])) if str(item)),
                status=status,
                attempts=max(0, int(raw.get("attempts") or 0)),
                max_attempts=max(1, int(raw.get("max_attempts", raw.get("maxAttempts", 3)) or 3)),
                evidence_ids=[str(item) for item in raw.get("evidence_ids", raw.get("evidenceIds", [])) if str(item)],
                last_error=str(raw.get("last_error", raw.get("lastError", "")) or ""),
                assigned_agent=str(raw.get("assigned_agent", raw.get("assignedAgent", "")) or ""),
            ))
        flow = cls(nodes, concurrency=concurrency)
        flow.snapshot.revision = max(0, int(payload.get("revision") or 0))
        flow.snapshot.active_agents = {str(k): str(v) for k, v in dict(payload.get("activeAgents") or {}).items()}
        flow.snapshot.write_locks = {str(k): str(v) for k, v in dict(payload.get("writeLocks") or {}).items()}
        # Reconcile locks and assignments rather than trusting stale external state.
        running = {node.id: node for node in flow.snapshot.nodes if node.status is NodeStatus.RUNNING}
        flow.snapshot.active_agents = {agent: node for agent, node in flow.snapshot.active_agents.items() if node in running}
        flow.snapshot.write_locks = {scope: node for scope, node in flow.snapshot.write_locks.items() if node in running}
        flow._refresh()
        return flow

    @classmethod
    def from_plan(cls, plan: dict[str, Any], *, concurrency: int = 2) -> "DurableWorkflow":
        nodes: list[WorkflowNode] = []
        rows = plan.get("workstreams") if isinstance(plan.get("workstreams"), list) else []
        for index, raw in enumerate(rows, 1):
            if isinstance(raw, str):
                raw = {"title": raw, "objective": raw}
            if not isinstance(raw, dict):
                continue
            node_id = str(raw.get("id") or f"W{index:02d}").upper()
            write_scopes = raw.get("write_scopes") or raw.get("writeScopes") or []
            nodes.append(WorkflowNode(
                id=node_id,
                title=str(raw.get("title") or raw.get("objective") or node_id),
                objective=str(raw.get("objective") or raw.get("title") or node_id),
                owner=str(raw.get("owner") or "orchestrator"),
                dependencies=tuple(str(item).upper() for item in raw.get("dependencies", []) if str(item)),
                done_when=tuple(str(item) for item in (raw.get("done_when") or raw.get("doneWhen") or []) if str(item)),
                write_scopes=tuple(str(item) for item in write_scopes if str(item)),
                max_attempts=max(1, int(raw.get("max_attempts") or 3)),
            ))
        if not nodes:
            steps = plan.get("steps") if isinstance(plan.get("steps"), list) else ["Complete the mission"]
            for index, step in enumerate(steps, 1):
                nodes.append(WorkflowNode(
                    id=f"W{index:02d}",
                    title=str(step)[:100],
                    objective=str(step),
                    dependencies=(f"W{index - 1:02d}",) if index > 1 else (),
                ))
        return cls(nodes, concurrency=concurrency)

    def _normalise(self) -> None:
        ids = [node.id for node in self.snapshot.nodes]
        if len(ids) != len(set(ids)):
            raise WorkflowConflict("Workflow node IDs must be unique")
        known = set(ids)
        for node in self.snapshot.nodes:
            missing = [dep for dep in node.dependencies if dep not in known]
            if missing:
                raise WorkflowConflict(f"Node {node.id} references missing dependencies: {missing}")
        self._refresh()

    def _refresh(self) -> None:
        states = {node.id: node.status for node in self.snapshot.nodes}
        for node in self.snapshot.nodes:
            if node.status not in {NodeStatus.PENDING, NodeStatus.READY, NodeStatus.BLOCKED}:
                continue
            dependency_states = [states.get(dep) for dep in node.dependencies]
            if any(state in {NodeStatus.FAILED, NodeStatus.CANCELLED} for state in dependency_states):
                node.status = NodeStatus.BLOCKED
            elif all(state in {NodeStatus.COMPLETED, NodeStatus.VERIFIED, NodeStatus.SKIPPED} for state in dependency_states):
                node.status = NodeStatus.READY
            else:
                node.status = NodeStatus.BLOCKED if node.dependencies else NodeStatus.READY
        self.snapshot.completed = bool(self.snapshot.nodes) and all(
            node.status in {NodeStatus.COMPLETED, NodeStatus.VERIFIED, NodeStatus.SKIPPED}
            for node in self.snapshot.nodes
        )
        self.snapshot.blocked = not self.snapshot.completed and not any(
            node.status in {NodeStatus.READY, NodeStatus.RUNNING} for node in self.snapshot.nodes
        )

    def ready(self) -> list[WorkflowNode]:
        self._refresh()
        capacity = max(0, self.concurrency - len(self.snapshot.active_agents))
        return [node for node in self.snapshot.nodes if node.status is NodeStatus.READY][:capacity]

    def start(self, node_id: str, *, agent: str | None = None) -> WorkflowNode:
        node = self.get(node_id)
        self._refresh()
        if node.status is not NodeStatus.READY:
            raise WorkflowConflict(f"Node {node_id} is not ready")
        agent = agent or node.owner
        for scope in node.write_scopes:
            owner = self.snapshot.write_locks.get(scope)
            if owner and owner != node.id:
                raise WorkflowConflict(f"Write scope {scope} is locked by {owner}")
        for scope in node.write_scopes:
            self.snapshot.write_locks[scope] = node.id
        node.status = NodeStatus.RUNNING
        node.attempts += 1
        node.assigned_agent = agent
        self.snapshot.active_agents[agent] = node.id
        self.snapshot.revision += 1
        return node

    def complete(self, node_id: str, *, evidence_ids: list[str] | None = None, verified: bool = False) -> WorkflowNode:
        node = self.get(node_id)
        if node.status is not NodeStatus.RUNNING:
            raise WorkflowConflict(f"Node {node_id} is not running")
        node.evidence_ids = list(dict.fromkeys(evidence_ids or node.evidence_ids))
        node.status = NodeStatus.VERIFIED if verified else NodeStatus.COMPLETED
        self._release(node)
        self.snapshot.revision += 1
        self._refresh()
        return node

    def fail(self, node_id: str, error: str, *, retryable: bool = True) -> WorkflowNode:
        node = self.get(node_id)
        node.last_error = str(error)
        self._release(node)
        if retryable and node.attempts < node.max_attempts:
            node.status = NodeStatus.READY
        else:
            node.status = NodeStatus.FAILED
        self.snapshot.revision += 1
        self._refresh()
        return node

    def reassign(self, node_id: str, agent: str) -> WorkflowNode:
        node = self.get(node_id)
        if node.status is NodeStatus.RUNNING:
            self._release(node)
            node.status = NodeStatus.READY
        node.owner = agent
        node.assigned_agent = ""
        self.snapshot.revision += 1
        return node

    def cancel(self) -> None:
        for node in self.snapshot.nodes:
            if node.status not in {NodeStatus.COMPLETED, NodeStatus.VERIFIED, NodeStatus.SKIPPED}:
                node.status = NodeStatus.CANCELLED
        self.snapshot.active_agents.clear()
        self.snapshot.write_locks.clear()
        self.snapshot.revision += 1
        self._refresh()

    def get(self, node_id: str) -> WorkflowNode:
        for node in self.snapshot.nodes:
            if node.id == node_id:
                return node
        raise WorkflowConflict(f"Unknown workflow node: {node_id}")

    def _release(self, node: WorkflowNode) -> None:
        for scope, owner in list(self.snapshot.write_locks.items()):
            if owner == node.id:
                self.snapshot.write_locks.pop(scope, None)
        for agent, active_node in list(self.snapshot.active_agents.items()):
            if active_node == node.id:
                self.snapshot.active_agents.pop(agent, None)

    def to_json(self) -> str:
        return json.dumps(self.snapshot.to_dict(), ensure_ascii=False, sort_keys=True)
