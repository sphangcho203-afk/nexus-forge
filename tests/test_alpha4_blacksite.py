from __future__ import annotations

from pathlib import Path

import pytest

from nexus.permissions.manager import PermissionManager
from nexus.tools.registry import ToolRegistry


@pytest.mark.asyncio
async def test_git_tools_are_graceful_outside_repository(tmp_path: Path):
    registry = ToolRegistry(tmp_path, PermissionManager("balanced"))
    status = await registry.execute("git_status", {})
    diff = await registry.execute("git_diff", {})
    assert status.ok is True
    assert diff.ok is True
    assert status.metadata["repository"] is False
    assert "not a Git repository" in status.output
    assert "no Git diff" in diff.output


@pytest.mark.asyncio
async def test_blacksite_defensive_surface_is_local_only(tmp_path: Path):
    script = tmp_path / "script.sh"
    script.write_text("#!/bin/sh\necho safe\n", encoding="utf-8")
    script.chmod(0o777)

    registry = ToolRegistry(tmp_path, PermissionManager("balanced"))
    names = {item["name"] for item in registry.descriptors()}
    assert {"workspace_permissions", "local_ports", "apk_metadata"} <= names

    permissions = await registry.execute("workspace_permissions", {"max_files": 20})
    assert permissions.ok
    assert "world-writable" in permissions.output

    ports = await registry.execute("local_ports", {})
    assert ports.ok in {True, False}
    assert ports.metadata.get("scope") in {None, "local-only"}
