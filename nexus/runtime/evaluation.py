from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any, Callable

from nexus.providers.health import CircuitState, FailureCategory, ProviderHealthRegistry, classify_failure
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.kernel_v4 import StrategyMode, select_strategy
from nexus.runtime.workflow import DurableWorkflow, WorkflowNode
from nexus.runtime.budgets import BudgetExceeded, MissionBudget, MissionBudgetLimits
from nexus.runtime.team import AgentTeamCoordinator, TeamConflict
from nexus.skills.registry import SkillBudget, SkillManifest, SkillStep


EVALUATION_PROTOCOL = "NEXUS_EVALUATION_V1"


@dataclass(slots=True, frozen=True)
class BenchmarkCase:
    id: str
    description: str
    run: Callable[[], tuple[bool, str]]


@dataclass(slots=True)
class BenchmarkResult:
    id: str
    description: str
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "passed": self.passed,
            "detail": self.detail,
        }


@dataclass(slots=True)
class EvaluationReport:
    results: list[BenchmarkResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for item in self.results if item.passed)

    @property
    def failed(self) -> int:
        return len(self.results) - self.passed

    @property
    def score(self) -> float:
        if not self.results:
            return 0.0
        return round(self.passed / len(self.results), 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": EVALUATION_PROTOCOL,
            "passed": self.passed,
            "failed": self.failed,
            "total": len(self.results),
            "score": self.score,
            "results": [item.to_dict() for item in self.results],
            "boundary": (
                "This deterministic harness validates NEXUS control logic, not the intelligence "
                "or factual quality of an external model provider."
            ),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)


def _strategy_case(task: str, expected: StrategyMode, risk: str = "low") -> tuple[bool, str]:
    profile = analyse_task(task, ceiling=40)
    strategy = select_strategy(profile, risk=risk)
    return strategy.mode is expected, f"selected={strategy.mode.value}; expected={expected.value}"


def _failure_case(message: str, expected: FailureCategory) -> tuple[bool, str]:
    actual = classify_failure(message)
    return actual is expected, f"classified={actual.value}; expected={expected.value}"


def _workflow_case() -> tuple[bool, str]:
    flow = DurableWorkflow(
        [
            WorkflowNode("inspect", "Inspect", "Map workspace"),
            WorkflowNode("change", "Change", "Apply edit", dependencies=("inspect",), write_scopes=("src",)),
            WorkflowNode("verify", "Verify", "Run checks", dependencies=("change",)),
        ],
        concurrency=2,
    )
    first = flow.ready()
    if [node.id for node in first] != ["inspect"]:
        return False, f"unexpected initial ready nodes: {[node.id for node in first]}"
    flow.start("inspect", agent="explorer")
    flow.complete("inspect", evidence_ids=["e1"], verified=True)
    flow.start("change", agent="implementer")
    flow.complete("change", evidence_ids=["e2"])
    flow.start("verify", agent="tester")
    flow.complete("verify", evidence_ids=["e3"], verified=True)
    snapshot = flow.snapshot.to_dict()
    ok = bool(snapshot["completed"]) and not snapshot["blocked"] and not snapshot["writeLocks"]
    return ok, f"completed={snapshot['completed']}; revision={snapshot['revision']}"



def _budget_case() -> tuple[bool, str]:
    budget = MissionBudget(MissionBudgetLimits(
        cycles=2, provider_calls=2, tool_calls=3, workspace_writes=1,
        shell_calls=1, network_calls=1, estimated_tokens=1000, elapsed_seconds=60,
    ))
    budget.consume_tool({"name": "atomic_edit", "risk": "workspace_write"})
    try:
        budget.consume_tool({"name": "write_file", "risk": "workspace_write"})
    except BudgetExceeded as exc:
        return exc.metric.value == "workspace_writes", f"blocked={exc.metric.value}; utilisation={budget.utilisation()}"
    return False, "workspace mutation was not bounded"


def _team_case() -> tuple[bool, str]:
    flow = DurableWorkflow.from_plan({"workstreams": [
        {"id": "W01", "objective": "Map", "owner": "explorer"},
        {"id": "W02", "objective": "Review", "owner": "reviewer"},
    ]}, concurrency=1)
    team = AgentTeamCoordinator.from_workflow(flow, max_parallel=1)
    team.start("W01", agent="explorer")
    capacity_blocked = False
    try:
        team.start("W02", agent="reviewer")
    except TeamConflict:
        capacity_blocked = True
    team.complete("W01", evidence_ids=["E01"])
    handoff = team.handoff("W02", to_agent="security", reason="security boundary")
    ok = capacity_blocked and handoff.to_agent == "security" and team.get("W02").agent == "security"
    return ok, f"capacityBlocked={capacity_blocked}; handoff={handoff.from_agent}->{handoff.to_agent}"


def _provider_circuit_case() -> tuple[bool, str]:
    registry = ProviderHealthRegistry(circuit_threshold=2)
    registry.failure("primary", "connection refused")
    row = registry.failure("primary", "connection refused")
    ok = row.circuit_state is CircuitState.OPEN and not registry.begin_attempt("primary")
    return ok, f"state={row.state.value}; circuit={row.circuit_state.value}; failures={row.consecutive_failures}"


def _skill_contract_case() -> tuple[bool, str]:
    manifest = SkillManifest(
        id="evaluation-skill", name="Evaluation", description="Contract check", version="1.0.0",
        permissions=("read_workspace",), capabilities=("read-context",),
        budget=SkillBudget(max_steps=2, max_output_bytes=10000),
        steps=(SkillStep("read_file", {"path": "README.md"}),),
    )
    payload = manifest.to_dict()
    ok = payload["fingerprint"].startswith("skill_") and payload["budget"]["maxSteps"] == 2
    return ok, f"fingerprint={payload['fingerprint']}; risk={payload['risk']}"

def benchmark_cases() -> tuple[BenchmarkCase, ...]:
    return (
        BenchmarkCase(
            "strategy.fast",
            "A narrow explanation selects the fast cognitive profile.",
            lambda: _strategy_case("Explain recursion simply.", StrategyMode.FAST),
        ),
        BenchmarkCase(
            "strategy.standard",
            "A focused implementation with verification selects standard mode.",
            lambda: _strategy_case("Implement a validation fix and run focused tests.", StrategyMode.STANDARD),
        ),
        BenchmarkCase(
            "strategy.deep",
            "A repository-wide architecture mission selects deep mode.",
            lambda: _strategy_case(
                "Redesign the entire repository architecture, migrate every subsystem, and prepare a verified release.",
                StrategyMode.DEEP,
                "high",
            ),
        ),
        BenchmarkCase(
            "workflow.dependencies",
            "Dependency order, evidence, and write locks complete deterministically.",
            _workflow_case,
        ),
        BenchmarkCase(
            "provider.authentication",
            "Authentication failures receive a typed category.",
            lambda: _failure_case("401 unauthorized: invalid API key", FailureCategory.AUTHENTICATION),
        ),
        BenchmarkCase(
            "provider.quota",
            "Quota failures receive a typed category.",
            lambda: _failure_case("429 usage limit reached", FailureCategory.QUOTA),
        ),
        BenchmarkCase(
            "provider.network",
            "Network failures receive a typed category.",
            lambda: _failure_case("DNS name resolution failed while offline", FailureCategory.NETWORK),
        ),
        BenchmarkCase(
            "provider.malformed",
            "Malformed model responses receive a typed category.",
            lambda: _failure_case("JSON schema decode error", FailureCategory.MALFORMED),
        ),
        BenchmarkCase(
            "mission.budget",
            "Mission budgets block unbounded workspace mutation.",
            _budget_case,
        ),
        BenchmarkCase(
            "team.handoff",
            "Specialist capacity and handoffs remain deterministic.",
            _team_case,
        ),
        BenchmarkCase(
            "provider.circuit",
            "Repeated provider failures open a recovery circuit.",
            _provider_circuit_case,
        ),
        BenchmarkCase(
            "skill.contract",
            "Skills declare stable identity, permissions, and execution budgets.",
            _skill_contract_case,
        ),
    )


def run_evaluation() -> EvaluationReport:
    report = EvaluationReport()
    for case in benchmark_cases():
        try:
            passed, detail = case.run()
        except Exception as exc:  # pragma: no cover - defensive harness boundary
            passed, detail = False, f"{type(exc).__name__}: {exc}"
        report.results.append(BenchmarkResult(case.id, case.description, bool(passed), str(detail)))
    return report
