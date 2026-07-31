from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import re
from typing import Any


class TaskKind(StrEnum):
    CHAT = "chat"
    EXPLAIN = "explain"
    RESEARCH = "research"
    INSPECT = "inspect"
    CODE = "code"
    DEBUG = "debug"
    TEST = "test"
    REVIEW = "review"
    SECURITY = "security"
    RELEASE = "release"
    DOCUMENT = "document"
    ARCHITECTURE = "architecture"
    INTEGRATION = "integration"
    PERFORMANCE = "performance"


class Complexity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(slots=True, frozen=True)
class TaskProfile:
    kind: TaskKind
    complexity: Complexity
    agent: str
    evidence_required: bool
    verification_required: bool
    max_iterations: int
    context_budget: int
    confidence: float
    signals: tuple[str, ...] = ()


_PATTERNS: tuple[tuple[TaskKind, str, tuple[str, ...]], ...] = (
    (TaskKind.ARCHITECTURE, "architect", ("architecture", "design system", "brain", "orchestration", "task graph", "loop engineering")),
    (TaskKind.INTEGRATION, "integration", ("integration", "termux", "android", "bridge", "provider connection", "platform", "path")),
    (TaskKind.PERFORMANCE, "performance", ("performance", "benchmark", "latency", "slow", "optimise", "optimize")),
    (TaskKind.SECURITY, "security", ("security", "audit", "secret", "permission", "vulnerability", "hardening", "threat")),
    (TaskKind.RELEASE, "release-manager", ("release", "package", "wheel", "checksum", "archive", "installer", "publish")),
    (TaskKind.DEBUG, "debugging", ("debug", "error", "exception", "traceback", "broken", "fails", "failure", "bug")),
    (TaskKind.TEST, "test-engineer", ("test", "pytest", "coverage", "regression", "verify build")),
    (TaskKind.REVIEW, "reviewer", ("review", "critique", "find issues", "risks", "quality")),
    (TaskKind.DOCUMENT, "documentation", ("document", "readme", "docs", "changelog", "guide")),
    (TaskKind.CODE, "coding", ("build", "implement", "create", "edit", "change", "refactor", "fix", "add feature")),
    (TaskKind.INSPECT, "orchestrator", ("inspect", "map", "repository", "workspace", "architecture", "analyse code", "analyze code")),
    (TaskKind.RESEARCH, "research", ("research", "compare", "sources", "look up", "investigate")),
    (TaskKind.EXPLAIN, "orchestrator", ("explain", "summarise", "summarize", "how does", "what is")),
)


def _contains(text: str, phrase: str) -> bool:
    if " " in phrase:
        return phrase in text
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def analyse_task(task: str, requested_agent: str = "orchestrator", ceiling: int = 12) -> TaskProfile:
    text = " ".join(task.lower().split())
    matched: list[tuple[TaskKind, str, list[str]]] = []
    for kind, agent, markers in _PATTERNS:
        hits = [marker for marker in markers if _contains(text, marker)]
        if hits:
            matched.append((kind, agent, hits))

    if matched:
        kind, inferred_agent, hits = matched[0]
    else:
        kind, inferred_agent, hits = TaskKind.CHAT, "orchestrator", []

    agent = requested_agent if requested_agent != "orchestrator" else inferred_agent
    length_score = min(len(task) // 350, 2)
    conjunction_score = min(sum(text.count(token) for token in (" and ", " then ", ",", ";")) // 3, 2)
    scope_score = 1 if any(word in text for word in ("entire", "all files", "whole repository", "architecture")) else 0
    action_score = 1 if kind in {TaskKind.CODE, TaskKind.DEBUG, TaskKind.RELEASE, TaskKind.SECURITY, TaskKind.ARCHITECTURE, TaskKind.INTEGRATION, TaskKind.PERFORMANCE} else 0
    score = length_score + conjunction_score + scope_score + action_score
    complexity = Complexity.LOW if score <= 1 else Complexity.MEDIUM if score <= 3 else Complexity.HIGH

    evidence_required = kind in {
        TaskKind.INSPECT, TaskKind.CODE, TaskKind.DEBUG, TaskKind.TEST,
        TaskKind.REVIEW, TaskKind.SECURITY, TaskKind.RELEASE, TaskKind.DOCUMENT,
        TaskKind.ARCHITECTURE, TaskKind.INTEGRATION, TaskKind.PERFORMANCE,
    }
    verification_required = kind in {
        TaskKind.CODE, TaskKind.DEBUG, TaskKind.TEST, TaskKind.SECURITY, TaskKind.RELEASE,
        TaskKind.ARCHITECTURE, TaskKind.INTEGRATION, TaskKind.PERFORMANCE,
    }
    base_iterations = {Complexity.LOW: 6, Complexity.MEDIUM: 10, Complexity.HIGH: 16}[complexity]
    if verification_required:
        base_iterations += 2
    max_iterations = max(3, min(ceiling, base_iterations))
    context_budget = {Complexity.LOW: 12_000, Complexity.MEDIUM: 24_000, Complexity.HIGH: 40_000}[complexity]
    confidence = 0.55 if not hits else min(0.95, 0.62 + 0.05 * len(hits))
    return TaskProfile(
        kind=kind,
        complexity=complexity,
        agent=agent,
        evidence_required=evidence_required,
        verification_required=verification_required,
        max_iterations=max_iterations,
        context_budget=context_budget,
        confidence=confidence,
        signals=tuple(hits[:8]),
    )


@dataclass(slots=True)
class EvidenceRecord:
    kind: str
    ok: bool
    detail: str
    source: str = "runtime"
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "ok": self.ok,
            "detail": self.detail,
            "source": self.source,
            "metadata": self.metadata,
        }


class EvidenceLedger:
    def __init__(self) -> None:
        self._records: list[EvidenceRecord] = []

    def add(self, record: EvidenceRecord) -> None:
        self._records.append(record)

    def recent(self, limit: int = 12) -> list[dict[str, Any]]:
        return [record.as_dict() for record in self._records[-limit:]]

    def has_successful_tool_evidence(self) -> bool:
        return any(record.kind == "tool_result" and record.ok for record in self._records)

    def has_verification(self) -> bool:
        return any(record.kind == "verification" and record.ok for record in self._records)

    def count(self) -> int:
        return len(self._records)


class ContextShaper:
    """Keeps provider context useful and bounded without hiding recent failures."""

    def __init__(self, budget: int) -> None:
        self.budget = max(4_000, budget)

    @staticmethod
    def _clip(value: str, limit: int) -> str:
        if len(value) <= limit:
            return value
        head = max(1, int(limit * 0.72))
        tail = max(1, limit - head - 40)
        return value[:head] + "\n…[context compacted]…\n" + value[-tail:]

    def workspace(self, workspace: dict[str, Any]) -> dict[str, Any]:
        mapped = str(workspace.get("map") or "")
        allowance = min(self.budget // 2, 24_000)
        return {"map": self._clip(mapped, allowance), "metadata": workspace.get("metadata", {})}

    def tool_results(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not results:
            return []
        selected = results[-8:]
        allowance = max(500, min(4_000, self.budget // max(8, len(selected) * 2)))
        shaped: list[dict[str, Any]] = []
        for item in selected:
            clone = dict(item)
            clone["output"] = self._clip(str(clone.get("output") or ""), allowance)
            shaped.append(clone)
        return shaped


@dataclass(slots=True)
class RecoveryState:
    consecutive_failures: int = 0
    repairs_used: int = 0
    last_failed_tool: str | None = None

    def observe(self, tool: str, ok: bool) -> None:
        if ok:
            self.consecutive_failures = 0
            self.last_failed_tool = None
            return
        self.consecutive_failures += 1
        self.last_failed_tool = tool

    def should_replan(self, max_repairs: int) -> bool:
        return self.consecutive_failures >= 2 and self.repairs_used < max_repairs

    def mark_repair(self) -> None:
        self.repairs_used += 1
        self.consecutive_failures = 0
