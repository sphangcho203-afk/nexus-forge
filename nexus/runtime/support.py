from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import zipfile
from typing import Any

import yaml

from nexus import __version__
from nexus.config.models import NexusConfig
from nexus.constants import DEFAULT_CRASH_DIR, DEFAULT_SUPPORT_DIR
from nexus.runtime.health import HealthReport
from nexus.utils.redaction import redact


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")




def _sanitize(value: Any, *, workspace: Path) -> Any:
    home = str(Path.home())
    workspace_text = str(workspace.resolve())
    if isinstance(value, dict):
        return {str(key): _sanitize(item, workspace=workspace) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize(item, workspace=workspace) for item in value]
    if isinstance(value, str):
        cleaned = redact(value)
        if workspace_text:
            cleaned = cleaned.replace(workspace_text, "$WORKSPACE")
        if home:
            cleaned = cleaned.replace(home, "~")
        return cleaned
    return value

def build_support_bundle(
    workspace: Path,
    config: NexusConfig,
    health: HealthReport,
    *,
    directory: Path = DEFAULT_SUPPORT_DIR,
    include_crashes: int = 3,
) -> Path:
    """Create a privacy-preserving support bundle with no credentials or source files."""
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"nexus-support-{_stamp()}.zip"
    manifest: dict[str, Any] = {
        "bundle_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "nexus_version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "termux": bool(os.getenv("TERMUX_VERSION") or "/com.termux/" in os.sys.prefix),
        "workspace_name": workspace.resolve().name,
        "privacy": "No credentials, session contents, memory records, source files, or command output are included.",
    }
    safe_config = config.model_dump(mode="json")
    for provider in safe_config.get("providers", {}).values():
        if isinstance(provider, dict) and provider.get("api_key_env"):
            provider["api_key_env"] = "[ENVIRONMENT VARIABLE NAME REDACTED]"

    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        archive.writestr("health.json", json.dumps(_sanitize(health.to_dict(), workspace=workspace), indent=2, ensure_ascii=False))
        archive.writestr("config.redacted.yaml", yaml.safe_dump(_sanitize(safe_config, workspace=workspace), sort_keys=False))
        if DEFAULT_CRASH_DIR.exists() and include_crashes > 0:
            crashes = sorted(DEFAULT_CRASH_DIR.glob("crash-*.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:include_crashes]
            for path in crashes:
                try:
                    archive.writestr(f"crashes/{path.name}", redact(path.read_text(encoding="utf-8")))
                except OSError:
                    continue
    try:
        os.chmod(destination, 0o600)
    except OSError:
        pass
    return destination
