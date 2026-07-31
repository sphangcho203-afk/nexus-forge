from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from nexus.core_rpc.server import NexusCoreServer
from nexus.permissions.mission_approval import MissionScale, assess_mission
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.mission import MissionStatus, MissionStore


class CaptureTransport:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    async def write(self, payload: dict) -> None:
        self.payloads.append(payload)


def test_large_repository_rebuild_requires_mission_approval() -> None:
    task = (
        "Rebuild the entire repository architecture, redesign the permission system, "
        "update all providers, run the full test matrix, package a release, and publish it."
    )
    profile = analyse_task(task, ceiling=20)
    assessment = assess_mission(task, profile)

    assert assessment.requires_approval is True
    assert assessment.scale in {MissionScale.LARGE, MissionScale.CRITICAL}
    assert assessment.risk in {"high", "critical"}
    assert "multi-file" in assessment.change_surface or "repository-wide" in assessment.change_surface
    assert assessment.reasons
    assert assessment.safeguards


def test_read_only_explanation_does_not_trigger_large_mission_gate() -> None:
    task = "Explain how the permission engine works without changing any files."
    profile = analyse_task(task, ceiling=20)
    assessment = assess_mission(task, profile)

    assert assessment.requires_approval is False
    assert assessment.scale is MissionScale.SMALL
    assert assessment.risk == "read-only"


def test_mission_approval_is_canonical_and_strict_mode_is_mission_scoped(tmp_path: Path) -> None:
    store = MissionStore(tmp_path)
    store.create(
        mission_id="mission-large",
        session_id="session-large",
        task_id="mission-large",
        task="Rebuild the entire repository",
        provider="mock",
        model="nexus-mock",
        agent="architect",
        workspace=str(tmp_path),
        permission_mode="balanced",
    )
    store.append("mission-large", "mission.scope.assessed", {
        "scale": "large",
        "risk": "high",
        "changeSurface": "multi-file or cross-system",
        "summary": "Rebuild the entire repository",
        "requiresApproval": True,
    })
    waiting = store.append("mission-large", "mission.approval.requested", {
        "approvalId": "mission_approval_1",
        "scale": "large",
        "risk": "high",
        "changeSurface": "multi-file or cross-system",
        "summary": "Rebuild the entire repository",
    })

    assert waiting.status is MissionStatus.WAITING
    assert waiting.phase == "MISSION_APPROVAL"
    assert waiting.mission_approval["status"] == "pending"
    assert waiting.blockers[-1]["kind"] == "mission_approval"

    resumed = store.append("mission-large", "mission.approval.resolved", {
        "approvalId": "mission_approval_1",
        "decision": "approve_strict",
        "accepted": True,
        "permissionMode": "strict",
        "scale": "large",
        "risk": "high",
    })

    assert resumed.status is MissionStatus.RUNNING
    assert resumed.permission_mode == "strict"
    assert resumed.mission_approval["status"] == "approved"
    assert not [item for item in resumed.blockers if item.get("kind") == "mission_approval"]
    assert resumed.to_ui_dict()["missionApproval"]["status"] == "approved"


@pytest.mark.asyncio
async def test_mission_approval_response_resolves_exact_request(tmp_path: Path) -> None:
    transport = CaptureTransport()
    server = NexusCoreServer(tmp_path, transport=transport)
    task = "Rebuild the entire repository and package a release"
    profile = analyse_task(task, ceiling=20)
    assessment = assess_mission(task, profile)
    future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
    server.pending_mission_approvals["mission_approval_test"] = {
        "future": future,
        "task_id": "task-large",
        "session_id": "session-large",
        "provider": "mock",
        "model": "nexus-mock",
        "strict_available": True,
        "assessment": assessment,
    }

    result = await server._mission_approval_respond(
        {"approvalId": "mission_approval_test", "decision": "approve_strict", "note": ""},
        None,
    )

    assert result["accepted"] is True
    assert result["permissionMode"] == "strict"
    assert future.result() == "approve_strict"
    event = transport.payloads[-1]["params"]
    assert event["type"] == "mission.approval.resolved"
    assert event["data"]["decision"] == "approve_strict"


def _rpc_read_until(proc, predicate, timeout: float = 8.0):
    import json
    import time

    deadline = time.monotonic() + timeout
    seen = []
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise AssertionError(f"core stopped early: {proc.stderr.read()}")
            continue
        payload = json.loads(line)
        seen.append(payload)
        if predicate(payload):
            return payload, seen
    raise AssertionError(f"timed out; messages={seen}")


def test_large_agent_task_waits_before_provider_execution(tmp_path: Path) -> None:
    import json
    import os
    import subprocess
    import sys

    from nexus.component_integrity import client_initialize_params

    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    env["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    proc = subprocess.Popen(
        [sys.executable, "-m", "nexus.core_rpc", "--workspace", str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        bufsize=1,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:
        def send(request_id: int, method: str, params: dict) -> None:
            proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}) + "\n")
            proc.stdin.flush()

        send(1, "initialize", client_initialize_params("mission-gate-test"))
        _rpc_read_until(proc, lambda payload: payload.get("id") == 1)
        send(2, "session.create", {"provider": "mock", "model": "nexus-mock"})
        session_response, _ = _rpc_read_until(proc, lambda payload: payload.get("id") == 2)
        session_id = session_response["result"]["sessionId"]

        send(3, "agent.submit", {
            "sessionId": session_id,
            "task": "Rebuild the entire repository architecture, redesign all provider flows, run the full test matrix, and package a release.",
            "provider": "mock",
            "model": "nexus-mock",
            "agent": "orchestrator",
        })
        submit, _ = _rpc_read_until(proc, lambda payload: payload.get("id") == 3)
        task_id = submit["result"]["taskId"]
        requested, before = _rpc_read_until(
            proc,
            lambda payload: payload.get("method") == "event"
            and payload.get("params", {}).get("task_id") == task_id
            and payload.get("params", {}).get("type") == "mission.approval.requested",
        )
        event_types = [
            payload.get("params", {}).get("type")
            for payload in before
            if payload.get("method") == "event" and payload.get("params", {}).get("task_id") == task_id
        ]
        assert "model.request.started" not in event_types
        approval_id = requested["params"]["data"]["approvalId"]

        send(4, "mission.approval.respond", {
            "approvalId": approval_id,
            "decision": "approve_strict",
            "note": "test approval",
        })
        response, approval_messages = _rpc_read_until(proc, lambda payload: payload.get("id") == 4)
        assert response["result"]["permissionMode"] == "strict"
        completed, after = _rpc_read_until(
            proc,
            lambda payload: payload.get("method") == "event"
            and payload.get("params", {}).get("task_id") == task_id
            and payload.get("params", {}).get("type") == "task.completed",
            timeout=15.0,
        )
        assert completed["params"]["data"]["status"] == "completed"
        combined = [*approval_messages, *after]
        after_types = [
            payload.get("params", {}).get("type")
            for payload in combined
            if payload.get("method") == "event" and payload.get("params", {}).get("task_id") == task_id
        ]
        assert "mission.approval.resolved" in after_types
        assert "agent.started" in after_types
        assert "brain.initialized" in after_types
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
