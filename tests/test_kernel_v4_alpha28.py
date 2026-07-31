from nexus.runtime.intelligence import analyse_task
from nexus.runtime.kernel_v4 import (
    ActionProposal, StrategyMode, WorldModel, build_contract, select_strategy,
)


def test_deep_strategy_and_contract_are_deterministic(tmp_path):
    task = "Rebuild the entire repository architecture, update all modules, verify every platform, and prepare a release"
    profile = analyse_task(task, ceiling=40)
    strategy = select_strategy(profile, risk="high", unknown_count=5)
    assert strategy.mode is StrategyMode.DEEP
    contract = build_contract(
        task=task,
        profile=profile,
        strategy=strategy,
        workspace=str(tmp_path),
        permission_mode="strict",
        agent="architect",
        plan={
            "scope": {"included": ["repository"], "excluded": ["production"]},
            "unknowns": ["platform compatibility"],
            "invariants": ["preserve user data"],
            "verification": ["run tests"],
            "completion_criteria": ["all checks pass"],
        },
    )
    first = contract.contract_id
    second = contract.contract_id
    assert first == second
    payload = contract.to_dict()
    assert payload["protocol"] == "NEXUS_TASK_CONTRACT_V4"
    assert payload["strategy"] == "deep"
    assert "Verify after the final workspace mutation." in payload["invariants"]


def test_world_model_tracks_observed_facts_and_unknowns():
    world = WorldModel(unknowns=["Which test command is canonical?"])
    fact = world.observe("pytest is configured in pyproject.toml", source="read_file:pyproject.toml")
    world.resolve_unknown("Which test command is canonical?")
    assert fact.id in world.facts
    assert world.revision == 2
    assert world.to_dict()["unknowns"] == []


def test_action_fingerprint_changes_with_arguments():
    a = ActionProposal("tool", "W01", "read", "inspect", "file contents", 0.8, tool="read_file", arguments={"path": "a.py"})
    b = ActionProposal("tool", "W01", "read", "inspect", "file contents", 0.8, tool="read_file", arguments={"path": "b.py"})
    assert a.fingerprint() != b.fingerprint()
