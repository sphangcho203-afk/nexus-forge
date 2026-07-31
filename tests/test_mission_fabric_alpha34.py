from datetime import datetime, timedelta, timezone

import pytest

from nexus.providers.health import CircuitState, ProviderHealthRegistry, ProviderState
from nexus.runtime.budgets import (
    BudgetExceeded,
    MissionBudget,
    MissionBudgetLimits,
)
from nexus.runtime.team import AgentTeamCoordinator, AssignmentStatus, TeamConflict
from nexus.runtime.workflow import DurableWorkflow
from nexus.skills.registry import SkillBudget, SkillManifest, SkillStep


def test_mission_budget_blocks_unbounded_workspace_mutation():
    budget = MissionBudget(MissionBudgetLimits(
        cycles=4,
        provider_calls=4,
        tool_calls=4,
        workspace_writes=1,
        shell_calls=2,
        network_calls=2,
        estimated_tokens=1000,
        elapsed_seconds=60,
    ))
    budget.consume_tool({"name": "atomic_edit", "risk": "workspace_write"})
    with pytest.raises(BudgetExceeded) as captured:
        budget.consume_tool({"name": "write_file", "risk": "workspace_write"})
    assert captured.value.metric.value == "workspace_writes"
    assert budget.snapshot()["violation"]["metric"] == "workspace_writes"


def test_agent_team_tracks_specialist_handoffs_and_capacity():
    flow = DurableWorkflow.from_plan({"workstreams": [
        {"id": "W01", "objective": "Map architecture", "owner": "explorer"},
        {"id": "W02", "objective": "Review risks", "owner": "reviewer"},
    ]}, concurrency=1)
    team = AgentTeamCoordinator.from_workflow(flow, max_parallel=1)
    first = team.start("W01", agent="explorer")
    assert first.status is AssignmentStatus.RUNNING
    with pytest.raises(TeamConflict):
        team.start("W02", agent="reviewer")
    team.complete("W01", evidence_ids=["E01"])
    handoff = team.handoff("W02", to_agent="security", reason="Security boundary requires specialist review")
    assert handoff.from_agent == "reviewer"
    assert handoff.to_agent == "security"
    assert team.get("W02").status is AssignmentStatus.READY


def test_provider_circuit_opens_then_allows_one_recovery_probe():
    registry = ProviderHealthRegistry(circuit_threshold=2)
    registry.failure("primary", "connection refused")
    row = registry.failure("primary", "connection refused")
    assert row.circuit_state is CircuitState.OPEN
    assert row.state is ProviderState.OFFLINE
    assert registry.begin_attempt("primary") is False

    row.cooldown_until = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    assert registry.begin_attempt("primary") is True
    assert row.circuit_state is CircuitState.HALF_OPEN
    assert registry.begin_attempt("primary") is False
    recovered = registry.success("primary", latency_ms=25)
    assert recovered.circuit_state is CircuitState.CLOSED
    assert recovered.available() is True
    assert recovered.mean_latency_ms == 25


def test_skill_manifest_has_stable_fingerprint_and_declared_budget():
    manifest = SkillManifest(
        id="hello-skill",
        name="Hello",
        description="Read a file",
        version="1.0.0",
        permissions=("read_workspace",),
        capabilities=("read-context",),
        budget=SkillBudget(max_steps=2, max_output_bytes=10_000),
        steps=(SkillStep("read_file", {"path": "README.md"}),),
    )
    assert manifest.fingerprint.startswith("skill_")
    assert manifest.to_dict()["budget"]["maxSteps"] == 2


def test_workspace_writing_skill_must_declare_permission():
    with pytest.raises(ValueError):
        SkillManifest(
            id="bad-writer",
            name="Bad Writer",
            description="Invalid permissions",
            version="1.0.0",
            risk="workspace_write",
            steps=(SkillStep("write_file", {"path": "x", "content": "y"}),),
        )

from nexus.providers.base import ProviderResponse
from nexus.permissions.manager import PermissionManager
from nexus.runtime.action_protocol import normalise_action
from nexus.runtime.brain import CognitiveCore
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.orchestrator import Orchestrator
from nexus.runtime.planner import normalise_plan
from nexus.sessions.manager import SessionManager
from nexus.tools.registry import ToolRegistry


def _delegation_plan():
    return normalise_plan({
        "goal": "Inspect the repository",
        "steps": ["Inspect repository structure"],
        "workstreams": [{
            "id": "W01",
            "title": "Inspect repository",
            "objective": "Inspect repository structure",
            "owner": "explorer",
            "done_when": ["Repository listing is observed"],
        }],
        "verification": ["Observe repository listing"],
        "completion_criteria": ["Repository structure is reported from observed evidence"],
    }, "Inspect the repository")


def test_action_protocol_accepts_one_scoped_delegation():
    action = normalise_action({
        "summary": "Move the focused work to architecture review",
        "action": {
            "type": "delegate",
            "agent": "architect",
            "workItem": "W01",
            "reason": "The repository boundary needs an architecture specialist",
        },
    }, default_focus="W01")
    assert action["delegate"]["agent"] == "architect"
    assert "tool" not in action


def test_cognitive_core_handoff_changes_owner_without_claiming_evidence():
    profile = analyse_task("Inspect the repository")
    brain = CognitiveCore(
        task="Inspect the repository",
        profile=profile,
        plan=_delegation_plan(),
        contract={},
        tool_descriptors=[{"name": "list_directory"}],
    )
    brain.begin_cycle()
    action = normalise_action({
        "delegate": {
            "agent": "architect",
            "workItem": "W01",
            "reason": "Architecture ownership is required before deeper inspection",
        }
    }, default_focus="W01")
    critique = brain.critique(action, evidence_required=True, verification_required=False)
    assert critique.accepted is True
    reflection = brain.observe_handoff(
        to_agent="architect",
        reason=action["delegate"]["reason"],
        work_item_id="W01",
    )
    assert brain.work_items[0].owner == "architect"
    assert brain.tool_evidence is False
    assert reflection.progress is True


class _DelegatingRouter:
    primary = "scripted"
    model = "scripted-model"

    def __init__(self):
        self.responses = [
            _delegation_plan(),
            {
                "summary": "Hand inspection to the architecture specialist",
                "delegate": {
                    "agent": "architect",
                    "workItem": "W01",
                    "reason": "The focused work requires architecture boundary analysis",
                },
            },
            {
                "summary": "Inspect the repository root",
                "brain": {
                    "focus": "W01",
                    "intent": "Collect observed repository structure",
                    "expected": "A directory listing that supports the report",
                },
                "tool": {"name": "list_directory", "arguments": {"path": "."}},
            },
            {
                "final": "Repository structure was inspected through the delegated architecture workstream.",
                "claims": [],
            },
        ]
        self.index = 0

    async def complete(self, messages, *, temperature=0.1):
        payload = self.responses[self.index]
        self.index += 1
        return ProviderResponse(
            content=__import__("json").dumps(payload),
            model=self.model,
            provider=self.primary,
            raw={
                "nexusRoute": {
                    "primary": self.primary,
                    "selected": self.primary,
                    "fallbackUsed": False,
                    "attempts": [{"provider": self.primary, "status": "selected"}],
                    "health": {"state": "ready", "circuit_state": "closed"},
                }
            },
        )


@pytest.mark.asyncio
async def test_orchestrator_executes_provider_proposed_specialist_handoff(tmp_path):
    router = _DelegatingRouter()
    orchestrator = Orchestrator(
        router,
        ToolRegistry(tmp_path, PermissionManager("autonomous")),
        SessionManager(tmp_path / "sessions"),
        max_iterations=8,
    )
    session = await orchestrator.run(
        "Inspect the repository",
        router.primary,
        router.model,
        auto_approve=True,
    )
    assert session.status == "completed"
    handoffs = [event for event in session.events if event.type == "agent_handoff"]
    assert len(handoffs) == 1
    assert handoffs[0].data["fromAgent"] == "explorer"
    assert handoffs[0].data["toAgent"] == "architect"
    assert any(event.type == "tool_result" for event in session.events)

from nexus.agents import get_manifest
from nexus.runtime.capabilities import (
    SpecialistCapabilityError,
    decide_specialist_capability,
    enforce_specialist_capability,
)


def test_specialist_permissions_are_enforced_independently_of_mission_approval():
    architect = get_manifest("architect")
    denied = decide_specialist_capability(
        architect,
        {"name": "atomic_edit", "risk": "workspace_write"},
    )
    assert denied.allowed is False
    assert denied.missing_scopes == ("write_workspace",)
    with pytest.raises(SpecialistCapabilityError):
        enforce_specialist_capability(
            architect,
            {"name": "atomic_edit", "risk": "workspace_write"},
        )

    coding = get_manifest("coding")
    allowed = enforce_specialist_capability(
        coding,
        {"name": "atomic_edit", "risk": "workspace_write"},
    )
    assert allowed.allowed is True


def test_provider_reported_usage_replaces_response_text_estimate():
    budget = MissionBudget(MissionBudgetLimits(
        cycles=4,
        provider_calls=4,
        tool_calls=4,
        workspace_writes=1,
        shell_calls=2,
        network_calls=2,
        estimated_tokens=1000,
        elapsed_seconds=60,
    ))
    response = ProviderResponse(
        content="tiny",
        model="m",
        provider="p",
        usage={"total_tokens": 321},
    )
    budget.consume_provider_response(response)
    assert budget.usage.estimated_tokens == 321
