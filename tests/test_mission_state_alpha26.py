from __future__ import annotations

import json
from pathlib import Path

import pytest

from nexus.runtime.mission import (
    MissionLedgerError,
    MissionStatus,
    MissionStore,
    ProviderHealth,
    replay_mission,
)


def create(store: MissionStore, mission_id: str = "task_alpha26"):
    return store.create(
        mission_id=mission_id,
        session_id="session-1",
        task_id=mission_id,
        task="Implement canonical mission state",
        provider="mock",
        model="nexus-mock",
        agent="architect",
        workspace="/workspace",
        permission_mode="balanced",
        mode="agent",
    )


def test_mission_replay_is_deterministic(tmp_path: Path):
    store = MissionStore(tmp_path)
    create(store)
    store.append("task_alpha26", "contract.created", {
        "goal": "Implement canonical mission state",
        "permissionMode": "balanced",
    })
    store.append("task_alpha26", "plan.created", {
        "plan": {
            "workstreams": [
                {"id": "W01", "title": "Event ledger", "status": "ready"},
                {"id": "W02", "title": "Reducer", "dependencies": ["W01"]},
            ]
        }
    })
    store.append("task_alpha26", "brain.focus", {
        "focusId": "W01", "focus": "Build event ledger", "progressPercent": 20,
    })
    store.append("task_alpha26", "tool.started", {
        "name": "write_file", "arguments": {"path": "mission.py"}, "summary": "Write ledger",
    })
    store.append("task_alpha26", "tool.completed", {
        "name": "write_file", "arguments": {"path": "mission.py"}, "ok": True,
        "output": "mission.py written", "metadata": {"changed": True},
    })
    store.append("task_alpha26", "verification.completed", {
        "message": "Focused tests passed",
        "evidence": [{"kind": "verification", "ok": True, "source": "pytest"}],
    })
    final_state = store.append("task_alpha26", "task.completed", {"status": "completed"})

    replayed = replay_mission(store.events("task_alpha26"))
    assert replayed.to_dict() == final_state.to_dict()
    assert replayed.status is MissionStatus.COMPLETED
    assert replayed.progress_percent == 100
    assert replayed.focus_id == "W01"
    assert replayed.work_graph[0]["id"] == "W01"
    assert replayed.event_count == 8


def test_hash_chain_detects_tampering(tmp_path: Path):
    store = MissionStore(tmp_path)
    create(store)
    store.append("task_alpha26", "brain.focus", {"focusId": "W01", "focus": "Reducer"})

    ledger = tmp_path / "task_alpha26.jsonl"
    rows = ledger.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(rows[1])
    tampered["data"]["focus"] = "Fabricated result"
    rows[1] = json.dumps(tampered)
    ledger.write_text("\n".join(rows) + "\n", encoding="utf-8")

    with pytest.raises(MissionLedgerError, match="hash mismatch"):
        MissionStore(tmp_path).state("task_alpha26", refresh=True)


def test_sequence_and_duplicate_creation_are_guarded(tmp_path: Path):
    store = MissionStore(tmp_path)
    first = create(store)
    second = create(store)
    assert first.to_dict() == second.to_dict()
    assert len(store.events("task_alpha26")) == 1


def test_provider_failure_enters_recoverable_blocked_state(tmp_path: Path):
    store = MissionStore(tmp_path)
    create(store)
    state = store.append("task_alpha26", "provider.failed", {
        "category": "quota",
        "provider": "openai",
        "model": "gpt-5.6",
        "message": "Usage limit reached",
        "retryable": True,
    })
    assert state.status is MissionStatus.BLOCKED
    assert state.provider_health is ProviderHealth.QUOTA_LIMITED
    assert state.blockers[-1]["kind"] == "provider"


def test_permission_wait_and_resume(tmp_path: Path):
    store = MissionStore(tmp_path)
    create(store)
    waiting = store.append("task_alpha26", "permission.requested", {
        "approvalId": "approval-1",
        "tool": "atomic_edit",
        "risk": "workspace_write",
        "summary": "Edit runtime files",
    })
    assert waiting.status is MissionStatus.WAITING
    resumed = store.append("task_alpha26", "permission.resolved", {
        "approvalId": "approval-1", "decision": "allow_once",
    })
    assert resumed.status is MissionStatus.RUNNING
    assert not [item for item in resumed.blockers if item.get("approvalId") == "approval-1"]


def test_ui_snapshot_is_compact_but_operationally_complete(tmp_path: Path):
    store = MissionStore(tmp_path)
    create(store)
    store.append("task_alpha26", "plan.created", {
        "plan": {"workstreams": [{"id": "W01", "title": "Reducer", "status": "active"}]},
    })
    state = store.append("task_alpha26", "brain.focus", {
        "focusId": "W01",
        "focus": "Build the canonical reducer",
        "progressPercent": 25,
    })
    snapshot = state.to_ui_dict()

    assert snapshot["missionId"] == "task_alpha26"
    assert snapshot["focusId"] == "W01"
    assert snapshot["progressPercent"] == 25
    assert snapshot["workGraph"][0]["id"] == "W01"
    assert "activity" not in snapshot
    assert "evidence" not in snapshot
    assert "toolRuns" not in snapshot
    assert "lastEventHash" not in snapshot
