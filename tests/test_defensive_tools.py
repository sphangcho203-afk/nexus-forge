from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from nexus.permissions.manager import PermissionManager
from nexus.tools.registry import ToolRegistry


@pytest.mark.asyncio
async def test_defensive_local_tools_are_registered_and_work(tmp_path: Path):
    (tmp_path / "sample.py").write_text("value = eval(user_input)\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    payload = b"NEXUS"
    (tmp_path / "artifact.bin").write_bytes(payload)

    registry = ToolRegistry(tmp_path, PermissionManager("balanced"))
    names = {item["name"] for item in registry.descriptors()}
    assert {"security_audit", "hash_file", "binary_inspect", "dependency_inventory"} <= names

    audit = await registry.execute("security_audit", {"max_files": 20})
    assert audit.ok
    assert "python-eval" in audit.output

    digest = await registry.execute("hash_file", {"path": "artifact.bin"})
    assert digest.ok
    assert digest.output == hashlib.sha256(payload).hexdigest()

    binary = await registry.execute("binary_inspect", {"path": "artifact.bin"})
    assert binary.ok
    assert "SHA-256" in binary.output

    dependencies = await registry.execute("dependency_inventory", {})
    assert dependencies.ok
    assert "pyproject.toml" in dependencies.output


@pytest.mark.asyncio
async def test_defensive_tools_cannot_escape_workspace(tmp_path: Path):
    registry = ToolRegistry(tmp_path, PermissionManager("balanced"))
    with pytest.raises(Exception):
        await registry.execute("hash_file", {"path": "../outside.txt"})
