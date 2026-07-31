from __future__ import annotations

from nexus.component_integrity import client_initialize_params

import json
from pathlib import Path
import zipfile

import pytest

from nexus.auth.store import CredentialStore
from nexus.config.loader import load_config_report, save_config
from nexus.config.models import NexusConfig
from nexus.exceptions import SessionError
from nexus.runtime.crash_reports import write_crash_report
from nexus.runtime.health import repair_local_state, run_health_checks
from nexus.runtime.support import build_support_bundle
from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session


def test_corrupt_config_is_archived_and_defaults_restored(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text("routing: [broken", encoding="utf-8")
    report = load_config_report(path)
    assert report.recovered is True
    assert report.archived_path is not None and report.archived_path.exists()
    assert report.config.routing.default_provider == "mock"
    assert path.exists()
    assert load_config_report(path, recover=False).config.routing.default_model == "nexus-mock"


def test_save_config_keeps_backup(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text("routing:\n  default_provider: mock\n", encoding="utf-8")
    save_config(NexusConfig(), path)
    backup = path.with_suffix(".yaml.bak")
    assert backup.exists()
    assert "default_provider" in backup.read_text(encoding="utf-8")


def test_session_id_rejects_path_traversal(tmp_path: Path):
    manager = SessionManager(tmp_path / "sessions")
    with pytest.raises(SessionError):
        manager.load("../auth")


def test_corrupt_sessions_are_quarantined(tmp_path: Path):
    manager = SessionManager(tmp_path / "sessions")
    manager.save(Session(task="healthy", provider="mock", model="nexus-mock"))
    damaged = manager.directory / "damaged.json"
    damaged.write_text("{not-json", encoding="utf-8")
    assert len(manager.scan_issues()) == 1
    moved = manager.quarantine_corrupt()
    assert len(moved) == 1
    assert moved[0].parent.name == "corrupt"
    assert not damaged.exists()
    assert len(manager.list()) == 1


def test_crash_report_redacts_credentials(tmp_path: Path):
    try:
        raise RuntimeError("api_key=super-secret-value")
    except RuntimeError as exc:
        path = write_crash_report(exc, component="test", directory=tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "super-secret-value" not in text
    assert "[REDACTED]" in text


def test_health_repair_and_support_bundle_are_private(tmp_path: Path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    config_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    session_dir = data_dir / "sessions"
    checkpoint_dir = data_dir / "checkpoints"
    crash_dir = data_dir / "crash-reports"
    support_dir = data_dir / "support"
    auth_path = config_dir / "auth.json"
    config_path = config_dir / "config.yaml"

    monkeypatch.setattr("nexus.runtime.health.CONFIG_DIR", config_dir)
    monkeypatch.setattr("nexus.runtime.health.DATA_DIR", data_dir)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_SESSION_DIR", session_dir)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_CHECKPOINT_DIR", checkpoint_dir)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_CRASH_DIR", crash_dir)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_SUPPORT_DIR", support_dir)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_AUTH_PATH", auth_path)
    monkeypatch.setattr("nexus.runtime.health.DEFAULT_CONFIG_PATH", config_path)
    monkeypatch.setattr("nexus.runtime.support.DEFAULT_CRASH_DIR", crash_dir)

    credentials = CredentialStore(auth_path)
    credentials.set("gemini", "secret-key-material")
    sessions = SessionManager(session_dir)
    (session_dir / "broken.json").write_text("bad", encoding="utf-8")
    config = NexusConfig()

    report = run_health_checks(workspace, config, credentials, sessions)
    assert report.status in {"pass", "warning"}
    repaired = repair_local_state(workspace, config, credentials, sessions)
    assert not sessions.scan_issues()
    assert any(item["action"] == "quarantine_session" for item in repaired["actions"])

    crash_dir.mkdir(parents=True, exist_ok=True)
    (crash_dir / "crash-test.json").write_text('{"token":"secret-key-material"}', encoding="utf-8")
    bundle = build_support_bundle(workspace, config, report, directory=support_dir)
    assert bundle.exists()
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        assert {"manifest.json", "health.json", "config.redacted.yaml"} <= names
        combined = "\n".join(archive.read(name).decode("utf-8") for name in names)
    assert "secret-key-material" not in combined
    assert "auth.json" not in names


@pytest.mark.asyncio
async def test_core_exposes_hardening_capabilities(tmp_path: Path, monkeypatch):
    from nexus.core_rpc.server import NexusCoreServer

    monkeypatch.setattr("nexus.core_rpc.server.ensure_default_config", lambda: None)
    monkeypatch.setattr("nexus.core_rpc.server.load_config", lambda: NexusConfig())
    server = NexusCoreServer(workspace=tmp_path)
    initialized = await server._initialize(client_initialize_params("test-client"), None)
    capabilities = initialized["capabilities"]
    assert capabilities["healthChecks"] is True
    assert capabilities["localRepair"] is True
    assert capabilities["supportBundles"] is True
    assert capabilities["crashReports"] is True
