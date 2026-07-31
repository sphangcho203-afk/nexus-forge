from nexus.component_integrity import client_initialize_params
from pathlib import Path

import pytest

from nexus.permissions.manager import PermissionManager
from nexus.runtime.capabilities import detect_model_capabilities
from nexus.runtime.checkpoints import CheckpointManager
from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session
from nexus.tools.registry import ToolRegistry


def test_checkpoint_round_trip(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = workspace / "main.py"
    target.write_text("print('before')\n", encoding="utf-8")
    manager = CheckpointManager(tmp_path / "checkpoints", workspace)
    checkpoint = manager.create(["main.py", "new.txt"], label="before edit")
    target.write_text("print('after')\n", encoding="utf-8")
    (workspace / "new.txt").write_text("created", encoding="utf-8")
    result = manager.restore(checkpoint.id)
    assert target.read_text(encoding="utf-8") == "print('before')\n"
    assert not (workspace / "new.txt").exists()
    assert result["restored"] == ["main.py"]
    assert result["removed"] == ["new.txt"]


@pytest.mark.asyncio
async def test_atomic_edit_creates_rollback_checkpoint(tmp_path: Path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "a.txt").write_text("one\n", encoding="utf-8")
    checkpoint_root = tmp_path / "checkpoints"
    monkeypatch.setattr("nexus.tools.registry.DEFAULT_CHECKPOINT_DIR", checkpoint_root)
    permissions = PermissionManager("autonomous")
    registry = ToolRegistry(workspace, permissions)
    result = await registry.execute("atomic_edit", {"changes": [
        {"path": "a.txt", "content": "two\n"},
        {"path": "b.txt", "content": "new\n"},
    ]}, auto_approve=True)
    assert result.ok
    checkpoint_id = result.metadata["checkpoint_id"]
    assert (workspace / "a.txt").read_text(encoding="utf-8") == "two\n"
    restored = await registry.execute("checkpoint_restore", {"checkpoint_id": checkpoint_id}, auto_approve=True)
    assert restored.ok
    assert (workspace / "a.txt").read_text(encoding="utf-8") == "one\n"
    assert not (workspace / "b.txt").exists()


def test_session_resume_and_fork(tmp_path: Path):
    manager = SessionManager(tmp_path / "sessions")
    parent = Session(task="fix tests", provider="mock", model="nexus-mock")
    manager.save(parent)
    resumed = manager.resume(parent.id)
    assert resumed.status == "running"
    assert resumed.events[-1].type == "session_resumed"
    child = manager.fork(parent.id)
    assert child.id != parent.id
    assert child.parent_id == parent.id
    assert child.events[-1].type == "session_forked"


def test_model_capability_detection():
    gemini = detect_model_capabilities("gemini", "gemini-2.0-flash")
    assert gemini.streaming and gemini.tools and gemini.vision and gemini.long_context
    embedding = detect_model_capabilities("openai", "text-embedding-3-small")
    assert not embedding.tools

def test_checkpoint_rejects_workspace_escape(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    manager = CheckpointManager(tmp_path / "checkpoints", workspace)
    with pytest.raises(Exception):
        manager.create(["../outside.txt"], label="escape")


@pytest.mark.asyncio
async def test_core_reports_reliability_capabilities(tmp_path: Path, monkeypatch):
    from nexus.core_rpc.server import NexusCoreServer
    from nexus.config.models import NexusConfig

    monkeypatch.setattr("nexus.core_rpc.server.ensure_default_config", lambda: None)
    monkeypatch.setattr("nexus.core_rpc.server.load_config", lambda: NexusConfig())
    server = NexusCoreServer(workspace=tmp_path)
    initialized = await server._initialize(client_initialize_params("test-client"), None)
    capabilities = initialized["capabilities"]
    assert capabilities["checkpoints"] is True
    assert capabilities["atomicTransactions"] is True
    assert capabilities["sessionResume"] is True
    assert capabilities["sessionFork"] is True
    assert capabilities["modelCapabilities"] is True
