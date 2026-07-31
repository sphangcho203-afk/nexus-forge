from __future__ import annotations

import os

import pytest

from nexus.agents import get_manifest, roster
from nexus.bridges.manager import AgentBridgeManager
from nexus.config.models import NexusConfig
from nexus.runtime.brain import CognitiveCore, WorkStatus, build_governed_bridge_prompt
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.loop_guard import LoopGuard
from nexus.runtime.planner import normalise_plan
from nexus.exceptions import NexusError


def _brain(task: str = "Inspect the repository") -> CognitiveCore:
    profile = analyse_task(task, ceiling=24)
    plan = normalise_plan(
        {
            "goal": task,
            "steps": ["Inspect relevant code", "Verify the result"],
            "verification": ["Run focused checks"],
            "completion_criteria": ["Evidence supports the result"],
        },
        task,
    )
    return CognitiveCore(
        task=task,
        profile=profile,
        plan=plan,
        contract={"goal": task},
        tool_descriptors=[
            {"name": "read_file", "risk": "read_only"},
            {"name": "atomic_edit", "risk": "workspace_write"},
            {"name": "shell", "risk": "system_change"},
            {"name": "git_diff", "risk": "read_only"},
        ],
    )


def test_brain_builds_dependency_graph_and_focus() -> None:
    brain = _brain()
    cycle = brain.begin_cycle()
    assert cycle["focusId"] == "W01"
    assert brain.work_items[0].status == WorkStatus.ACTIVE
    assert brain.work_items[1].dependencies == ("W01",)


def test_brain_rejects_unknown_tool_before_execution() -> None:
    brain = _brain()
    brain.begin_cycle()
    critique = brain.critique(
        {"tool": {"name": "invented_tool", "arguments": {}}, "brain": {"focus": "W01"}},
        evidence_required=True,
        verification_required=False,
    )
    assert not critique.accepted
    assert "unknown tool" in critique.violations[0]


def test_read_evidence_allows_non_modifying_inspection_to_finish() -> None:
    brain = _brain()
    brain.begin_cycle()
    reflection = brain.observe_tool(
        name="read_file", arguments={"path": "README.md"}, ok=True,
        output="contents", metadata={}, risk="read_only",
    )
    assert reflection.progress
    assert brain.tool_evidence
    assert brain.completion_gate(evidence_required=True, verification_required=False) == []


def test_modified_workspace_requires_independent_verification() -> None:
    brain = _brain("Implement a feature")
    brain.begin_cycle()
    brain.observe_tool(
        name="atomic_edit", arguments={"changes": []}, ok=True,
        output="changed", metadata={"checkpoint_id": "cp1"}, risk="workspace_write",
    )
    blocked = brain.completion_gate(evidence_required=True, verification_required=True)
    assert any("verification" in item for item in blocked)
    brain.observe_tool(
        name="shell", arguments={"command": ["pytest"]}, ok=True,
        output="10 passed", metadata={"exit_code": 0}, risk="system_change",
    )
    assert brain.completion_gate(evidence_required=True, verification_required=True) == []


def test_failure_reflection_classifies_quota_without_retry_fantasy() -> None:
    brain = _brain("Implement a feature")
    brain.begin_cycle()
    reflection = brain.observe_tool(
        name="shell", arguments={"command": ["codex"]}, ok=False,
        output="You've hit your usage limit", metadata={"exit_code": 1}, risk="system_change",
    )
    assert reflection.failure_class == "quota"
    assert "Stop provider-dependent retries" in reflection.strategy


def test_governed_bridge_prompt_forces_execution_and_verification() -> None:
    prompt = build_governed_bridge_prompt("Fix the tests", "codex", "/repo")
    assert "MANDATORY LOOP" in prompt
    assert "A plan is not completion" in prompt
    assert "Fix the tests" in prompt


def test_specialist_roster_is_structured_and_serious() -> None:
    manifests = list(roster())
    assert len(manifests) >= 12
    assert get_manifest("architect").tool_priorities
    assert "evidence" in get_manifest("reviewer").mission.lower() or get_manifest("reviewer").doctrine


def test_deep_brain_defaults_are_enabled() -> None:
    config = NexusConfig()
    assert config.agent.brain_mode == "deep"
    assert config.agent.max_iterations >= 20
    assert config.agent.max_repairs >= 3


def test_loop_guard_blocks_semantic_no_progress() -> None:
    guard = LoopGuard(20, max_repeats=10, max_no_progress=2)
    guard.observe("same", progress=False)
    guard.observe("same", progress=False)
    with pytest.raises(NexusError, match="No-progress"):
        guard.check(2, "read_file", {"path": "x"})


def test_termux_bridge_environment_preserves_runtime_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TERMUX_VERSION", "0.118")
    monkeypatch.setenv("PREFIX", "/data/data/com.termux/files/usr")
    monkeypatch.setenv("ANDROID_ROOT", "/system")
    monkeypatch.setenv("PROOT_TMP_DIR", "/tmp/proot")
    env = AgentBridgeManager._environment()
    assert env["ANDROID_ROOT"] == "/system"
    assert env["PROOT_TMP_DIR"] == "/tmp/proot"
    assert str(os.path.expanduser("~/bin")) in env["PATH"].split(os.pathsep)


def test_verification_before_mutation_does_not_verify_later_change():
    core = _brain()
    core.observe_tool(name="git_status", arguments={}, ok=True, output="clean", metadata={}, risk="read_only")
    assert core.verified is True
    core.observe_tool(name="write_file", arguments={"path": "x"}, ok=True, output="written", metadata={}, risk="workspace_write")
    assert core.modified is True
    assert core.verified is False


def test_read_only_shell_does_not_mark_workspace_modified():
    core = _brain()
    core.observe_tool(name="shell", arguments={"command": ["ls", "-la"]}, ok=True, output="files", metadata={"exit_code": 0, "command": ["ls", "-la"]}, risk="system_change")
    assert core.modified is False
    assert core.verified is False


def test_test_shell_verifies_without_being_treated_as_mutation():
    core = _brain()
    core.modified = True
    core.observe_tool(name="shell", arguments={"command": ["python", "-m", "pytest", "-q"]}, ok=True, output="passed", metadata={"exit_code": 0, "command": ["python", "-m", "pytest", "-q"]}, risk="system_change")
    assert core.modified is True
    assert core.verified is True
