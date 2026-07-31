from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from nexus.core_rpc.server import NexusCoreServer
from nexus.permissions.store import PermissionGrantStore


class CaptureTransport:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    async def write(self, payload: dict) -> None:
        self.payloads.append(payload)


def test_repository_grant_is_tool_specific_and_never_persists_sensitive(tmp_path: Path) -> None:
    store = PermissionGrantStore(tmp_path / "grants.json")
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    repo.mkdir()
    other.mkdir()

    store.grant(repo, "write_file", "workspace_write")
    store.grant(repo, "shell", "system_change")

    assert store.allows(repo, "write_file", "workspace_write")
    assert not store.allows(repo, "shell", "system_change")
    assert not store.allows(repo, "git_diff", "read_only")
    assert not store.allows(other, "write_file", "workspace_write")


@pytest.mark.asyncio
async def test_permission_response_resolves_the_exact_pending_request(tmp_path: Path) -> None:
    transport = CaptureTransport()
    server = NexusCoreServer(tmp_path, transport=transport)
    server.permission_grants = PermissionGrantStore(tmp_path / "grants.json")
    future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
    server.pending_approvals["approval_test"] = {
        "future": future,
        "task_id": "task_test",
        "session_id": "session_test",
        "tool": "write_file",
        "risk": "workspace_write",
    }

    result = await server._permission_respond(
        {"approvalId": "approval_test", "decision": "always_repo", "note": ""},
        None,
    )

    assert result["accepted"] is True
    assert future.result() is True
    assert server.permission_grants.allows(tmp_path, "write_file", "workspace_write")
    event = transport.payloads[-1]["params"]
    assert event["type"] == "permission.resolved"
    assert event["data"]["decision"] == "always_repo"
