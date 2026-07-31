from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import traceback
from typing import Any

from nexus import __version__
from nexus.constants import DEFAULT_CRASH_DIR
from nexus.utils.redaction import redact


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_crash_report(
    exc: BaseException,
    *,
    component: str,
    workspace: Path | None = None,
    directory: Path = DEFAULT_CRASH_DIR,
    context: dict[str, Any] | None = None,
) -> Path:
    """Write a redacted local crash report without credentials or file contents."""
    directory.mkdir(parents=True, exist_ok=True)
    report = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "nexus_version": __version__,
        "component": component,
        "exception_type": type(exc).__name__,
        "message": redact(str(exc)),
        "traceback": redact("".join(traceback.format_exception(type(exc), exc, exc.__traceback__))),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "termux": bool(os.getenv("TERMUX_VERSION") or "/com.termux/" in os.sys.prefix),
        "workspace_name": workspace.resolve().name if workspace else None,
        "context": {str(key): redact(str(value)) for key, value in (context or {}).items()},
    }
    path = directory / f"crash-{_stamp()}-{component.replace('/', '-')}.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path
