from __future__ import annotations

from typing import Any

from nexus import __version__
from nexus.agents import roster
from nexus.providers.health import CircuitState, FailureCategory, ProviderState
from nexus.runtime.budgets import BUDGET_PROTOCOL, limits_for_strategy
from nexus.runtime.capabilities import CAPABILITY_PROTOCOL
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.kernel_v4 import COGNITIVE_PROTOCOL, StrategyMode, select_strategy
from nexus.runtime.team import TEAM_PROTOCOL
from nexus.skills.registry import SKILL_PROTOCOL, SkillRegistry


FABRIC_PROTOCOL = "NEXUS_MISSION_FABRIC_V1"


def mission_fabric_report() -> dict[str, Any]:
    profiles: dict[str, Any] = {}
    examples = {
        StrategyMode.FAST: "Explain one focused concept.",
        StrategyMode.STANDARD: "Implement a focused repair and verify it.",
        StrategyMode.DEEP: "Redesign a repository-wide system and prepare a verified release.",
    }
    for mode, task in examples.items():
        profile = analyse_task(task, ceiling=64)
        strategy = select_strategy(profile, risk="high" if mode is StrategyMode.DEEP else "moderate")
        # Force the named profile in the report so the budgets remain stable even
        # when task classification heuristics evolve.
        if strategy.mode is not mode:
            strategy = type(strategy)(
                mode=mode,
                max_cycles={StrategyMode.FAST: 8, StrategyMode.STANDARD: 24, StrategyMode.DEEP: 48}[mode],
                context_budget={StrategyMode.FAST: 8_000, StrategyMode.STANDARD: 24_000, StrategyMode.DEEP: 64_000}[mode],
                parallelism={StrategyMode.FAST: 1, StrategyMode.STANDARD: 2, StrategyMode.DEEP: 4}[mode],
                verification_depth={StrategyMode.FAST: 1, StrategyMode.STANDARD: 2, StrategyMode.DEEP: 4}[mode],
                reflection_interval={StrategyMode.FAST: 4, StrategyMode.STANDARD: 3, StrategyMode.DEEP: 2}[mode],
                rationale=("Canonical mission-fabric profile",),
            )
        profiles[mode.value] = {
            "strategy": strategy.to_dict(),
            "budget": limits_for_strategy(strategy).to_dict(),
        }

    skills = SkillRegistry()
    return {
        "protocol": FABRIC_PROTOCOL,
        "version": __version__,
        "cognitiveProtocol": COGNITIVE_PROTOCOL,
        "budgetProtocol": BUDGET_PROTOCOL,
        "teamProtocol": TEAM_PROTOCOL,
        "capabilityProtocol": CAPABILITY_PROTOCOL,
        "skillProtocol": SKILL_PROTOCOL,
        "principles": [
            "Models propose; NEXUS governs.",
            "Permissions remain scoped.",
            "Mission budgets bound autonomy.",
            "Evidence decides completion.",
            "Provider failure does not erase mission state.",
            "Skills declare capabilities, permissions, risk, and budgets.",
        ],
        "missionProfiles": profiles,
        "providerMesh": {
            "states": [item.value for item in ProviderState],
            "circuits": [item.value for item in CircuitState],
            "failureCategories": [item.value for item in FailureCategory],
        },
        "agents": [manifest.to_dict() for manifest in roster()],
        "skills": [manifest.to_dict() for manifest in skills.list()],
        "boundaries": [
            "authorised workspaces only",
            "registered tools only",
            "no fabricated observations",
            "no silent permission widening",
            "no automatic publication without release evidence",
        ],
    }
