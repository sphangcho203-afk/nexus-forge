from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
import hashlib
import json
from typing import Any, Iterable

from nexus.runtime.intelligence import Complexity, TaskProfile


COGNITIVE_PROTOCOL = "NEXUS_COGNITIVE_KERNEL_V4"
TASK_CONTRACT_PROTOCOL = "NEXUS_TASK_CONTRACT_V4"


class StrategyMode(StrEnum):
    FAST = "fast"
    STANDARD = "standard"
    DEEP = "deep"


class ObligationStatus(StrEnum):
    OPEN = "open"
    SATISFIED = "satisfied"
    FAILED = "failed"
    WAIVED = "waived"


@dataclass(slots=True, frozen=True)
class StrategyProfile:
    mode: StrategyMode
    max_cycles: int
    context_budget: int
    parallelism: int
    verification_depth: int
    reflection_interval: int
    rationale: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["mode"] = self.mode.value
        value["rationale"] = list(self.rationale)
        return value


@dataclass(slots=True, frozen=True)
class TaskContractV4:
    goal: str
    workspace: str
    permission_mode: str
    task_kind: str
    complexity: str
    strategy: StrategyMode
    included_scope: tuple[str, ...]
    excluded_scope: tuple[str, ...]
    invariants: tuple[str, ...]
    unknowns: tuple[str, ...]
    completion_criteria: tuple[str, ...]
    verification_requirements: tuple[str, ...]
    agent: str = "orchestrator"
    protocol: str = TASK_CONTRACT_PROTOCOL

    def _identity_payload(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "goal": self.goal,
            "workspace": self.workspace,
            "permissionMode": self.permission_mode,
            "taskKind": self.task_kind,
            "complexity": self.complexity,
            "strategy": self.strategy.value,
            "agent": self.agent,
            "scope": {
                "included": list(self.included_scope),
                "excluded": list(self.excluded_scope),
            },
            "invariants": list(self.invariants),
            "unknowns": list(self.unknowns),
            "completionCriteria": list(self.completion_criteria),
            "verificationRequirements": list(self.verification_requirements),
        }

    @property
    def contract_id(self) -> str:
        raw = json.dumps(self._identity_payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "contract_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        return {**self._identity_payload(), "contractId": self.contract_id}


@dataclass(slots=True)
class WorldFact:
    id: str
    statement: str
    source: str
    confidence: float
    observed: bool = True
    revision: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class WorldModel:
    facts: dict[str, WorldFact] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    revision: int = 0

    def observe(self, statement: str, *, source: str, confidence: float = 1.0) -> WorldFact:
        statement = " ".join(statement.split()).strip()
        digest = hashlib.sha256(f"{source}\0{statement}".encode("utf-8")).hexdigest()[:12]
        fact = WorldFact(
            id=f"fact_{digest}",
            statement=statement,
            source=source,
            confidence=max(0.0, min(1.0, float(confidence))),
            observed=True,
            revision=self.revision + 1,
        )
        self.facts[fact.id] = fact
        self.revision += 1
        return fact

    def add_unknown(self, value: str) -> None:
        value = " ".join(value.split()).strip()
        if value and value not in self.unknowns:
            self.unknowns.append(value)
            self.revision += 1

    def resolve_unknown(self, value: str) -> None:
        if value in self.unknowns:
            self.unknowns.remove(value)
            self.revision += 1

    def to_dict(self, *, fact_limit: int = 80) -> dict[str, Any]:
        facts = sorted(self.facts.values(), key=lambda item: item.revision)[-fact_limit:]
        return {
            "revision": self.revision,
            "facts": [fact.to_dict() for fact in facts],
            "assumptions": list(self.assumptions),
            "unknowns": list(self.unknowns),
            "constraints": list(self.constraints),
            "risks": list(self.risks),
        }


@dataclass(slots=True)
class ProofObligation:
    id: str
    claim: str
    required_evidence: tuple[str, ...]
    status: ObligationStatus = ObligationStatus.OPEN
    evidence_ids: list[str] = field(default_factory=list)
    reason: str = ""

    def satisfy(self, evidence_ids: Iterable[str]) -> None:
        self.evidence_ids = list(dict.fromkeys(str(item) for item in evidence_ids if str(item)))
        self.status = ObligationStatus.SATISFIED if self.evidence_ids else ObligationStatus.OPEN

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "claim": self.claim,
            "requiredEvidence": list(self.required_evidence),
            "status": self.status.value,
            "evidenceIds": list(self.evidence_ids),
            "reason": self.reason,
        }


@dataclass(slots=True, frozen=True)
class ActionProposal:
    kind: str
    focus_id: str
    summary: str
    intent: str
    expected: str
    confidence: float
    tool: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    final: str = ""
    delegate_agent: str = ""

    def fingerprint(self) -> str:
        payload = {
            "kind": self.kind,
            "focus": self.focus_id,
            "tool": self.tool,
            "arguments": self.arguments,
            "final": self.final,
            "delegate": self.delegate_agent,
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "focusId": self.focus_id,
            "summary": self.summary,
            "intent": self.intent,
            "expected": self.expected,
            "confidence": self.confidence,
            "tool": self.tool,
            "arguments": dict(self.arguments),
            "final": self.final,
            "delegateAgent": self.delegate_agent,
            "fingerprint": self.fingerprint(),
        }


@dataclass(slots=True, frozen=True)
class ActionDecision:
    accepted: bool
    reasons: tuple[str, ...]
    warnings: tuple[str, ...] = ()
    required_approval: bool = False
    strategy_change: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "requiredApproval": self.required_approval,
            "strategyChange": self.strategy_change,
        }


@dataclass(slots=True)
class MissionReport:
    summary: str
    changed: list[str] = field(default_factory=list)
    verified: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": "NEXUS_MISSION_REPORT_V1",
            "summary": self.summary,
            "changed": list(self.changed),
            "verified": list(self.verified),
            "unresolved": list(self.unresolved),
            "evidenceIds": list(dict.fromkeys(self.evidence_ids)),
            "confidence": max(0.0, min(1.0, float(self.confidence))),
        }


def select_strategy(profile: TaskProfile, *, risk: str = "low", unknown_count: int = 0) -> StrategyProfile:
    rationale: list[str] = []
    if profile.complexity is Complexity.HIGH or risk in {"high", "critical"}:
        mode = StrategyMode.DEEP
        rationale.append("High complexity or high mission risk requires deeper decomposition and verification.")
    elif profile.complexity is Complexity.MEDIUM or profile.verification_required:
        mode = StrategyMode.STANDARD
        rationale.append("The mission requires structured execution and fresh verification.")
    else:
        mode = StrategyMode.FAST
        rationale.append("The mission is narrow enough for a compact evidence loop.")
    if unknown_count >= 4 and mode is StrategyMode.FAST:
        mode = StrategyMode.STANDARD
        rationale.append("Unresolved unknowns escalated the strategy from fast to standard.")
    if unknown_count >= 8 and mode is StrategyMode.STANDARD:
        mode = StrategyMode.DEEP
        rationale.append("A large unknown set requires deeper investigation before change.")

    if mode is StrategyMode.FAST:
        return StrategyProfile(mode, 6, 12_000, 1, 1, 3, tuple(rationale))
    if mode is StrategyMode.STANDARD:
        return StrategyProfile(mode, 14, 28_000, 2, 2, 2, tuple(rationale))
    return StrategyProfile(mode, 28, 56_000, 4, 3, 1, tuple(rationale))


def build_contract(
    *,
    task: str,
    profile: TaskProfile,
    strategy: StrategyProfile,
    workspace: str,
    permission_mode: str,
    agent: str,
    plan: dict[str, Any] | None = None,
) -> TaskContractV4:
    plan = plan or {}
    scope = plan.get("scope") if isinstance(plan.get("scope"), dict) else {}
    included = tuple(str(item) for item in scope.get("included", []) if str(item).strip()) or ("authorised workspace",)
    excluded = tuple(str(item) for item in scope.get("excluded", []) if str(item).strip()) or ("external systems without explicit authorization",)
    invariants = tuple(str(item) for item in plan.get("invariants", []) if str(item).strip()) + (
        "Never claim an unobserved result.",
        "Preserve unrelated behaviour.",
        "Verify after the final workspace mutation.",
    )
    unknowns = tuple(str(item) for item in plan.get("unknowns", []) if str(item).strip())
    completion = tuple(str(item) for item in plan.get("completion_criteria", []) if str(item).strip()) or (
        "The requested outcome is satisfied by observed evidence.",
    )
    verification = tuple(str(item) for item in plan.get("verification", []) if str(item).strip()) or (
        "Inspect resulting state.",
        "Run focused checks when permitted.",
    )
    return TaskContractV4(
        goal=task,
        workspace=workspace,
        permission_mode=permission_mode,
        task_kind=profile.kind.value,
        complexity=profile.complexity.value,
        strategy=strategy.mode,
        included_scope=included,
        excluded_scope=excluded,
        invariants=invariants,
        unknowns=unknowns,
        completion_criteria=completion,
        verification_requirements=verification,
        agent=agent,
    )
