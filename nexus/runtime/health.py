from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from typing import Any

from nexus import __version__
from nexus.auth.store import CredentialStore
from nexus.config.loader import inspect_config
from nexus.components import component_report
from nexus.config.models import NexusConfig
from nexus.constants import (
    CONFIG_DIR,
    DATA_DIR,
    DEFAULT_AUTH_PATH,
    DEFAULT_CHECKPOINT_DIR,
    DEFAULT_CONFIG_PATH,
    DEFAULT_CRASH_DIR,
    DEFAULT_DB_PATH,
    DEFAULT_SESSION_DIR,
    DEFAULT_SUPPORT_DIR,
)
from nexus.providers.registry import ProviderRegistry
from nexus.sessions.manager import SessionManager


@dataclass(slots=True)
class HealthCheck:
    id: str
    label: str
    status: str
    detail: str
    repair: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class HealthReport:
    version: str
    workspace: str
    status: str
    checks: list[HealthCheck] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "workspace": self.workspace,
            "status": self.status,
            "summary": {
                "pass": sum(item.status == "pass" for item in self.checks),
                "warning": sum(item.status == "warning" for item in self.checks),
                "fail": sum(item.status == "fail" for item in self.checks),
            },
            "checks": [item.to_dict() for item in self.checks],
        }


def _mode(path: Path) -> int | None:
    try:
        return path.stat().st_mode & 0o777
    except OSError:
        return None


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".nexus-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False




def _memory_state(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return True, "memory database not created"
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = connection.execute("PRAGMA quick_check").fetchone()
        finally:
            connection.close()
        detail = str(row[0] if row else "no result")
        return detail.lower() == "ok", detail
    except sqlite3.Error as exc:
        return False, str(exc)

def run_health_checks(
    workspace: Path,
    config: NexusConfig,
    credentials: CredentialStore | None = None,
    sessions: SessionManager | None = None,
) -> HealthReport:
    workspace = workspace.resolve()
    credentials = credentials or CredentialStore()
    sessions = sessions or SessionManager(DEFAULT_SESSION_DIR)
    checks: list[HealthCheck] = []

    def add(check_id: str, label: str, status: str, detail: object, repair: str | None = None) -> None:
        checks.append(HealthCheck(check_id, label, status, str(detail), repair))

    add("python", "Python runtime", "pass" if sys.version_info >= (3, 11) else "fail", sys.version.split()[0], "Install Python 3.11 or newer.")
    add("workspace_exists", "Workspace", "pass" if workspace.exists() and workspace.is_dir() else "fail", workspace, "Launch NEXUS from an existing directory.")
    add("workspace_read", "Workspace read access", "pass" if os.access(workspace, os.R_OK) else "fail", workspace, "Grant read access to the workspace.")
    add("workspace_write", "Workspace write access", "pass" if os.access(workspace, os.W_OK) else "warning", workspace, "Grant write access or use strict read-only work.")

    config_state = inspect_config(DEFAULT_CONFIG_PATH)
    add(
        "config",
        "Configuration",
        "pass" if config_state["valid"] else "warning",
        config_state["detail"],
        "Run /repair to archive the damaged configuration and recreate defaults.",
    )

    for check_id, label, path in (
        ("config_dir", "Configuration directory", CONFIG_DIR),
        ("data_dir", "Data directory", DATA_DIR),
        ("session_dir", "Session directory", DEFAULT_SESSION_DIR),
        ("checkpoint_dir", "Checkpoint directory", DEFAULT_CHECKPOINT_DIR),
        ("crash_dir", "Crash report directory", DEFAULT_CRASH_DIR),
        ("support_dir", "Support bundle directory", DEFAULT_SUPPORT_DIR),
    ):
        add(check_id, label, "pass" if _writable(path) else "fail", path, f"Make {path} writable.")

    if DEFAULT_AUTH_PATH.exists():
        mode = _mode(DEFAULT_AUTH_PATH)
        secure = mode is None or mode & 0o077 == 0
        add("auth_permissions", "Credential file permissions", "pass" if secure else "warning", oct(mode or 0), "Run /repair to apply mode 0600.")
    else:
        add("auth_permissions", "Credential file permissions", "pass", "credential store not created")

    try:
        metadata = credentials.metadata()
        add("auth_parse", "Credential store", "pass", f"{len(metadata)} saved provider credential(s)")
    except Exception as exc:
        add("auth_parse", "Credential store", "fail", exc, "Back up the credential file, remove the damaged copy, and reconnect providers.")

    issues = sessions.scan_issues()
    add(
        "sessions",
        "Session ledger",
        "pass" if not issues else "warning",
        "healthy" if not issues else f"{len(issues)} unreadable session file(s)",
        "Run /repair to quarantine unreadable session files.",
    )

    provider = config.routing.default_provider
    try:
        registry = ProviderRegistry(config, credentials)
        connected = provider == "mock" or registry.connected(provider)
        add(
            "provider",
            "Active provider",
            "pass" if connected else "warning",
            f"{provider}/{config.routing.default_model}",
            "Use /connect or switch to the mock provider.",
        )
    except Exception as exc:
        add("provider", "Active provider", "fail", exc, "Repair configuration or credential storage.")

    add("sqlite", "SQLite", "pass", sqlite3.sqlite_version)
    memory_ok, memory_detail = _memory_state(DEFAULT_DB_PATH)
    add("memory_db", "Memory database", "pass" if memory_ok else "fail", memory_detail, "Run /repair to archive the damaged memory database and start a clean ledger.")
    add("git", "Git", "pass" if shutil.which("git") else "warning", shutil.which("git") or "not installed", "Install git for repository workflows.")
    add("ripgrep", "Ripgrep", "pass" if shutil.which("rg") else "warning", shutil.which("rg") or "Python fallback available", "Install ripgrep for faster searches.")

    components = component_report()
    component_status = "pass" if components.status == "verified" else "fail" if components.status == "mismatch" else "warning"
    component_detail = (
        f"core {components.core_version} · native verified"
        if components.status == "verified"
        else f"core {components.core_version} · {components.status}"
    )
    add(
        "components",
        "Core/native integrity",
        component_status,
        component_detail,
        "Reinstall one complete NEXUS release archive, then run `nexus components`.",
    )

    try:
        free = shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else workspace).free
        threshold = 128 * 1024 * 1024
        add("disk", "Free storage", "pass" if free >= threshold else "warning", f"{free // (1024 * 1024)} MiB", "Free at least 128 MiB for sessions, checkpoints, and support bundles.")
    except OSError as exc:
        add("disk", "Free storage", "warning", exc)

    status = "fail" if any(item.status == "fail" for item in checks) else "warning" if any(item.status == "warning" for item in checks) else "pass"
    return HealthReport(__version__, str(workspace), status, checks)


def repair_local_state(workspace: Path, config: NexusConfig, credentials: CredentialStore | None = None, sessions: SessionManager | None = None) -> dict[str, Any]:
    credentials = credentials or CredentialStore()
    sessions = sessions or SessionManager(DEFAULT_SESSION_DIR)
    actions: list[dict[str, str]] = []

    for path in (CONFIG_DIR, DATA_DIR, DEFAULT_SESSION_DIR, DEFAULT_CHECKPOINT_DIR, DEFAULT_CRASH_DIR, DEFAULT_SUPPORT_DIR):
        path.mkdir(parents=True, exist_ok=True)
        actions.append({"action": "ensure_directory", "path": str(path), "status": "done"})

    if DEFAULT_AUTH_PATH.exists():
        try:
            os.chmod(DEFAULT_AUTH_PATH, 0o600)
            actions.append({"action": "secure_credentials", "path": str(DEFAULT_AUTH_PATH), "status": "done"})
        except OSError as exc:
            actions.append({"action": "secure_credentials", "path": str(DEFAULT_AUTH_PATH), "status": f"warning: {exc}"})
        state = credentials.inspect()
        if not state["valid"]:
            try:
                archived = credentials.quarantine_corrupt()
                if archived is not None:
                    actions.append({"action": "quarantine_credentials", "path": str(archived), "status": "done; reconnect providers"})
            except OSError as exc:
                actions.append({"action": "quarantine_credentials", "path": str(DEFAULT_AUTH_PATH), "status": f"warning: {exc}"})

    memory_ok, memory_detail = _memory_state(DEFAULT_DB_PATH)
    if not memory_ok and DEFAULT_DB_PATH.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archived = DEFAULT_DB_PATH.with_name(f"{DEFAULT_DB_PATH.stem}.corrupt-{stamp}{DEFAULT_DB_PATH.suffix}")
        try:
            os.replace(DEFAULT_DB_PATH, archived)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(DEFAULT_DB_PATH) + suffix)
                if sidecar.exists():
                    os.replace(sidecar, Path(str(archived) + suffix))
            actions.append({"action": "quarantine_memory", "path": str(archived), "status": "done"})
        except OSError as exc:
            actions.append({"action": "quarantine_memory", "path": str(DEFAULT_DB_PATH), "status": f"warning: {exc}"})

    quarantined = sessions.quarantine_corrupt()
    for path in quarantined:
        actions.append({"action": "quarantine_session", "path": str(path), "status": "done"})

    report = run_health_checks(workspace, config, credentials, sessions)
    return {"status": report.status, "actions": actions, "health": report.to_dict()}
