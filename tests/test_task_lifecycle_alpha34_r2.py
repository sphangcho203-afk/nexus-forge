from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from nexus.core_rpc.server import ApprovalTimeoutError, NexusCoreServer
from nexus.permissions.mission_approval import assess_mission
from nexus.runtime.intelligence import analyse_task
from nexus.runtime.mission import MissionStatus, MissionStore


class CaptureTransport:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    async def write(self, payload: dict) -> None:
        self.payloads.append(payload)

    def event_types(self) -> list[str]:
        return [
            payload["params"]["type"]
            for payload in self.payloads
            if payload.get("method") == "event"
        ]


async def wait_until(predicate, timeout: float = 2.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("condition did not become true before timeout")
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_mission_approval_expires_instead_of_waiting_forever(tmp_path: Path) -> None:
    transport = CaptureTransport()
    server = NexusCoreServer(tmp_path, transport=transport)
    server.approval_timeout_seconds = 0.01
    task = (
        "Rebuild the entire repository, update every provider, run the full test matrix, "
        "and package a release."
    )
    assessment = assess_mission(task, analyse_task(task, ceiling=20))
    assert assessment.requires_approval is True

    with pytest.raises(ApprovalTimeoutError, match="Mission approval expired"):
        await server._request_mission_approval(
            task_id="task-expiring-approval",
            session_id="session-expiring-approval",
            provider="mock",
            model="nexus-mock",
            assessment=assessment,
            strict_available=True,
        )

    assert not server.pending_mission_approvals
    assert "mission.approval.requested" in transport.event_types()
    assert "mission.approval.expired" in transport.event_types()


@pytest.mark.asyncio
async def test_unhandled_background_exception_becomes_terminal_failure(tmp_path: Path) -> None:
    transport = CaptureTransport()
    server = NexusCoreServer(tmp_path, transport=transport)

    async def fail_before_normal_handler() -> None:
        raise RuntimeError("preflight exploded")

    task = asyncio.create_task(fail_before_normal_handler())
    server._track_task(
        "task-unhandled",
        task,
        session_id="session-unhandled",
        provider="mock",
        model="nexus-mock",
    )

    await wait_until(lambda: "task.failed" in transport.event_types())

    failures = [
        payload["params"]["data"]
        for payload in transport.payloads
        if payload.get("method") == "event" and payload["params"]["type"] == "task.failed"
    ]
    assert failures[-1]["message"] == "preflight exploded"
    assert "task-unhandled" not in server.tasks


@pytest.mark.asyncio
async def test_watchdog_stops_silent_task_and_never_emits_cancelled(tmp_path: Path) -> None:
    transport = CaptureTransport()
    server = NexusCoreServer(tmp_path, transport=transport)
    server.task_stale_seconds = 0.05
    server.task_max_seconds = 10.0

    async def silent_task() -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            await server._emit_cancelled("task-silent", "session-silent")
            raise

    task = asyncio.create_task(silent_task())
    server._track_task(
        "task-silent",
        task,
        session_id="session-silent",
        provider="mock",
        model="nexus-mock",
    )

    await wait_until(lambda: "task.watchdog.triggered" in transport.event_types())
    await wait_until(task.done)

    event_types = transport.event_types()
    assert "task.failed" in event_types
    assert "task.cancelled" not in event_types
    failures = [
        payload["params"]["data"]
        for payload in transport.payloads
        if payload.get("method") == "event" and payload["params"]["type"] == "task.failed"
    ]
    assert failures[-1]["category"] == "runtime_stalled"
    assert "THINKING forever" in failures[-1]["message"]


def test_expired_approval_is_removed_from_durable_mission_state(tmp_path: Path) -> None:
    store = MissionStore(tmp_path)
    store.create(
        mission_id="mission-expired",
        session_id="session-expired",
        task_id="mission-expired",
        task="Rebuild the repository",
        provider="mock",
        model="nexus-mock",
        agent="architect",
        workspace=str(tmp_path),
        permission_mode="balanced",
    )
    store.append(
        "mission-expired",
        "mission.approval.requested",
        {"approvalId": "approval-expired", "risk": "high", "summary": "Repository rebuild"},
    )
    expired = store.append(
        "mission-expired",
        "mission.approval.expired",
        {"approvalId": "approval-expired", "message": "Approval expired"},
    )

    assert expired.mission_approval["status"] == "expired"
    assert not [item for item in expired.blockers if item.get("approvalId") == "approval-expired"]

    failed = store.append(
        "mission-expired",
        "task.failed",
        {"category": "approval_timeout", "message": "Approval expired"},
    )
    assert failed.status is MissionStatus.FAILED
    assert failed.phase == "FAILED"
