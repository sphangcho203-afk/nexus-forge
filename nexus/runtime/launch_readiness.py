from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from nexus import __version__
from nexus.auth.store import CredentialStore
from nexus.components import component_report
from nexus.config.loader import load_config
from nexus.runtime.evaluation import run_evaluation
from nexus.runtime.health import run_health_checks
from nexus.setup import setup_complete


LAUNCH_READINESS_PROTOCOL = "NEXUS_LAUNCH_READINESS_V1"


@dataclass(slots=True, frozen=True)
class LaunchGate:
    id: str
    label: str
    status: str
    detail: str
    action: str = ""
    blocking: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LaunchReadinessReport:
    version: str
    workspace: str
    gates: list[LaunchGate] = field(default_factory=list)

    @property
    def blocked(self) -> int:
        return sum(item.blocking and item.status == "fail" for item in self.gates)

    @property
    def warnings(self) -> int:
        return sum(item.status == "warning" for item in self.gates)

    @property
    def passed(self) -> int:
        return sum(item.status == "pass" for item in self.gates)

    @property
    def status(self) -> str:
        if self.blocked:
            return "blocked"
        if self.warnings:
            return "conditional"
        return "ready"

    @property
    def score(self) -> float:
        if not self.gates:
            return 0.0
        weights = {"pass": 1.0, "warning": 0.5, "fail": 0.0}
        return round(sum(weights[item.status] for item in self.gates) / len(self.gates), 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": LAUNCH_READINESS_PROTOCOL,
            "version": self.version,
            "workspace": self.workspace,
            "status": self.status,
            "summary": {
                "pass": self.passed,
                "warning": self.warnings,
                "blocked": self.blocked,
                "score": self.score,
            },
            "gates": [item.to_dict() for item in self.gates],
            "boundary": (
                "This report validates the installed NEXUS runtime and deterministic control plane. "
                "It does not certify third-party provider availability or physical devices that were not tested."
            ),
        }


def run_launch_readiness(workspace: Path) -> LaunchReadinessReport:
    workspace = workspace.resolve()
    config = load_config()
    credentials = CredentialStore()
    health = run_health_checks(workspace, config, credentials=credentials)
    components = component_report()
    evaluation = run_evaluation()
    report = LaunchReadinessReport(__version__, str(workspace))

    failed_health = [item.label for item in health.checks if item.status == "fail"]
    warning_health = [item.label for item in health.checks if item.status == "warning"]
    health_status = "fail" if failed_health else "warning" if warning_health else "pass"
    health_detail = (
        "all local health checks passed"
        if health_status == "pass"
        else f"failures: {', '.join(failed_health)}"
        if failed_health
        else f"warnings: {', '.join(warning_health)}"
    )
    report.gates.append(
        LaunchGate(
            "runtime.health",
            "Runtime health",
            health_status,
            health_detail,
            "Run `nexus health` and repair every failed check.",
            blocking=True,
        )
    )

    report.gates.append(
        LaunchGate(
            "components.integrity",
            "Core/native integrity",
            "pass" if components.status == "verified" else "fail",
            (
                f"core and native interface match {components.core_version}"
                if components.status == "verified"
                else f"component status: {components.status}"
            ),
            "Install one complete release archive; do not mix versions.",
            blocking=True,
        )
    )

    report.gates.append(
        LaunchGate(
            "control.evaluation",
            "Deterministic control evaluation",
            "pass" if evaluation.failed == 0 else "fail",
            f"{evaluation.passed}/{len(evaluation.results)} control benchmarks passed",
            "Run `nexus evaluate --json` and repair failed control benchmarks.",
            blocking=True,
        )
    )

    provider_check = next((item for item in health.checks if item.id == "provider"), None)
    provider_status = provider_check.status if provider_check else "warning"
    report.gates.append(
        LaunchGate(
            "provider.route",
            "Provider route",
            provider_status,
            provider_check.detail if provider_check else "provider state unavailable",
            "Use `/providers` to test and activate a healthy route, or use NEXUS Offline.",
            blocking=False,
        )
    )

    report.gates.append(
        LaunchGate(
            "operator.setup",
            "Operator setup",
            "pass" if setup_complete() else "warning",
            "native onboarding completed" if setup_complete() else "first-run onboarding is pending",
            "Launch `nexus` and finish NEXUS Initialization.",
            blocking=False,
        )
    )

    report.gates.append(
        LaunchGate(
            "workspace.access",
            "Workspace access",
            "pass" if workspace.is_dir() else "fail",
            str(workspace),
            "Launch NEXUS from an existing workspace.",
            blocking=True,
        )
    )

    report.gates.append(
        LaunchGate(
            "device.certification",
            "Physical device certification",
            "warning",
            "record a real Termux or desktop interaction pass before public stable claims",
            "Complete install, onboarding, mission, approval, recovery, and report flows on each claimed platform.",
            blocking=False,
        )
    )
    return report
