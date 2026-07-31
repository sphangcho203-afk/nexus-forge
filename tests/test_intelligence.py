from nexus.runtime.intelligence import (
    Complexity, ContextShaper, EvidenceLedger, EvidenceRecord, RecoveryState,
    TaskKind, analyse_task,
)


def test_task_analysis_selects_debug_agent_and_verification():
    profile = analyse_task("Debug this failing pytest traceback and fix the bug", ceiling=20)
    assert profile.kind == TaskKind.DEBUG
    assert profile.agent == "debugging"
    assert profile.evidence_required is True
    assert profile.verification_required is True
    assert profile.max_iterations >= 8


def test_requested_specialist_is_preserved():
    profile = analyse_task("Inspect the architecture", requested_agent="reviewer")
    assert profile.agent == "reviewer"


def test_context_shaper_keeps_recent_failure_and_bounds_output():
    results = [{"name": "read_file", "ok": True, "output": "x" * 9000} for _ in range(9)]
    results.append({"name": "shell", "ok": False, "output": "fatal" + "y" * 9000})
    shaped = ContextShaper(12_000).tool_results(results)
    assert len(shaped) == 8
    assert shaped[-1]["ok"] is False
    assert "fatal" in shaped[-1]["output"]
    assert "context compacted" in shaped[-1]["output"]


def test_evidence_ledger_distinguishes_tool_and_verification():
    ledger = EvidenceLedger()
    ledger.add(EvidenceRecord("tool_result", True, "read file", source="read_file"))
    assert ledger.has_successful_tool_evidence()
    assert not ledger.has_verification()
    ledger.add(EvidenceRecord("verification", True, "tests passed", source="shell"))
    assert ledger.has_verification()


def test_recovery_state_replans_after_two_failures():
    state = RecoveryState()
    state.observe("shell", False)
    assert not state.should_replan(2)
    state.observe("shell", False)
    assert state.should_replan(2)
    state.mark_repair()
    assert state.repairs_used == 1
    assert state.consecutive_failures == 0


def test_complex_task_receives_larger_context_budget():
    profile = analyse_task(
        "Inspect the entire repository architecture, review every provider, then refactor the routing layer and verify all tests",
        ceiling=30,
    )
    assert profile.complexity in {Complexity.MEDIUM, Complexity.HIGH}
    assert profile.context_budget >= 24_000
