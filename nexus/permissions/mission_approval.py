from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from nexus.runtime.intelligence import Complexity, TaskKind, TaskProfile


class MissionScale(StrEnum):
    SMALL = "small"
    STANDARD = "standard"
    LARGE = "large"
    CRITICAL = "critical"


_MUTATING_KINDS = {
    TaskKind.CODE,
    TaskKind.DEBUG,
    TaskKind.TEST,
    TaskKind.SECURITY,
    TaskKind.RELEASE,
    TaskKind.DOCUMENT,
    TaskKind.ARCHITECTURE,
    TaskKind.INTEGRATION,
    TaskKind.PERFORMANCE,
}

_HIGH_IMPACT_KINDS = {
    TaskKind.SECURITY,
    TaskKind.RELEASE,
    TaskKind.ARCHITECTURE,
    TaskKind.INTEGRATION,
}

_BROAD_SCOPE_MARKERS = (
    "entire repository",
    "whole repository",
    "all files",
    "every file",
    "across the project",
    "full rewrite",
    "rebuild",
    "redesign",
    "migration",
    "multi-agent",
    "production",
    "deploy",
    "release",
    "authentication",
    "permission system",
    "database schema",
    "cross-platform",
)

_CRITICAL_MARKERS = (
    "delete all",
    "wipe",
    "drop database",
    "production deploy",
    "rotate credentials",
    "system-wide",
    "root access",
    "danger-full-access",
)

_READ_ONLY_MARKERS = (
    "without changing",
    "without modifying",
    "do not change",
    "don't change",
    "read-only",
    "read only",
    "just explain",
    "only explain",
    "inspect only",
)

_ACTION_MARKERS = (
    "build",
    "implement",
    "change",
    "edit",
    "fix",
    "refactor",
    "rewrite",
    "replace",
    "remove",
    "migrate",
    "publish",
    "deploy",
    "install",
)


@dataclass(slots=True, frozen=True)
class MissionApprovalAssessment:
    scale: MissionScale
    requires_approval: bool
    score: int
    risk: str
    change_surface: str
    summary: str
    reasons: tuple[str, ...]
    likely_actions: tuple[str, ...]
    safeguards: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "scale": self.scale.value,
            "requiresApproval": self.requires_approval,
            "score": self.score,
            "risk": self.risk,
            "changeSurface": self.change_surface,
            "summary": self.summary,
            "reasons": list(self.reasons),
            "likelyActions": list(self.likely_actions),
            "safeguards": list(self.safeguards),
        }


def _compact(text: str, limit: int = 220) -> str:
    value = " ".join(text.split())
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def assess_mission(task: str, profile: TaskProfile) -> MissionApprovalAssessment:
    """Classify a mission before provider execution.

    Large mission approval is deliberately deterministic and provider-independent.
    The model cannot talk its way around this gate, and remembered tool grants do
    not satisfy it. The checkpoint applies once per large mission.
    """

    text = " ".join(task.lower().split())
    explicit_read_only = any(marker in text for marker in _READ_ONLY_MARKERS)
    if explicit_read_only or profile.kind not in _MUTATING_KINDS:
        return MissionApprovalAssessment(
            scale=MissionScale.SMALL,
            requires_approval=False,
            score=0,
            risk="read-only",
            change_surface="conversation",
            summary=_compact(task),
            reasons=("No workspace-changing intent was detected.",),
            likely_actions=("Reason and report without changing the workspace.",),
            safeguards=("Normal tool-level permissions still apply.",),
        )

    score = {Complexity.LOW: 1, Complexity.MEDIUM: 3, Complexity.HIGH: 6}[profile.complexity]
    reasons: list[str] = []

    broad_hits = [marker for marker in _BROAD_SCOPE_MARKERS if marker in text]
    critical_hits = [marker for marker in _CRITICAL_MARKERS if marker in text]
    action_hits = [marker for marker in _ACTION_MARKERS if marker in text]

    if profile.complexity is Complexity.HIGH:
        reasons.append("The task classifier marked this mission as high complexity.")
    if profile.kind in _HIGH_IMPACT_KINDS:
        score += 2
        reasons.append(f"{profile.kind.value.title()} work can affect architecture or release boundaries.")
    if broad_hits:
        score += min(4, 1 + len(broad_hits))
        reasons.append("The request spans a broad project surface: " + ", ".join(broad_hits[:3]) + ".")
    if critical_hits:
        score += 6
        reasons.append("The request includes a critical-impact operation: " + ", ".join(critical_hits[:2]) + ".")
    if len(action_hits) >= 3:
        score += 2
        reasons.append("The request combines several workspace-changing actions.")
    if len(task) > 900:
        score += 1
        reasons.append("The mission contains a long multi-part specification.")
    if profile.verification_required:
        reasons.append("Fresh verification will be required after workspace changes.")

    if score >= 11 or critical_hits:
        scale = MissionScale.CRITICAL
        risk = "critical"
        surface = "system or repository-wide"
    elif score >= 6:
        scale = MissionScale.LARGE
        risk = "high"
        surface = "multi-file or cross-system"
    elif score >= 3:
        scale = MissionScale.STANDARD
        risk = "moderate"
        surface = "focused workspace change"
    else:
        scale = MissionScale.SMALL
        risk = "low"
        surface = "limited workspace change"

    requires_approval = scale in {MissionScale.LARGE, MissionScale.CRITICAL}
    if not reasons:
        reasons.append("The mission changes workspace state.")

    likely_actions = ["Inspect the workspace and build a scoped work graph."]
    if profile.kind in {TaskKind.CODE, TaskKind.DEBUG, TaskKind.ARCHITECTURE, TaskKind.INTEGRATION}:
        likely_actions.append("Create or modify one or more project files.")
    if profile.verification_required:
        likely_actions.append("Run tests, checks, or build verification after changes.")
    if profile.kind is TaskKind.RELEASE:
        likely_actions.append("Build and package release artifacts.")
    if profile.kind is TaskKind.SECURITY:
        likely_actions.append("Inspect security-sensitive configuration and permissions.")

    safeguards = (
        "Tool-level approvals remain active after this mission checkpoint.",
        "NEXUS creates checkpoints before atomic workspace mutations when supported.",
        "Completion requires fresh evidence after the last change.",
    )
    return MissionApprovalAssessment(
        scale=scale,
        requires_approval=requires_approval,
        score=score,
        risk=risk,
        change_surface=surface,
        summary=_compact(task),
        reasons=tuple(reasons[:5]),
        likely_actions=tuple(likely_actions[:5]),
        safeguards=safeguards,
    )
