from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any, Callable

from nexus.providers.health import FailureCategory, classify_failure
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.kernel_v4 import StrategyMode, select_strategy
from nexus.runtime.workflow import DurableWorkflow, WorkflowNode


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
