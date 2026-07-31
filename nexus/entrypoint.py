from __future__ import annotations

import os
from pathlib import Path
import sys

from nexus.components import candidate_ui_binaries, component_report


def _candidate_ui_binaries() -> list[Path]:
    """Compatibility hook used by tests and downstream launch wrappers."""
    return [path for path, _source in candidate_ui_binaries()]


def _launch_forge_ui() -> tuple[bool, str | None]:
    candidates = [(path, "entrypoint") for path in _candidate_ui_binaries()]
    report = component_report(candidates)
    binary = Path(report.active_native) if report.active_native else None
    if binary is None:
        if report.status == "mismatch":
            versions = ", ".join(
                f"{item.version or 'unknown'} at {item.path}"
                for item in report.native_candidates
                if item.executable
            )
            return False, (
                f"NEXUS component mismatch: Python core {report.core_version}, native interface {versions}. "
                "A mixed release was blocked before startup. Reinstall one complete archive and run `nexus components`."
            )
        return False, None

    env = os.environ.copy()
    env.setdefault("NEXUS_CORE_PYTHON", sys.executable)
    env.setdefault("NEXUS_CORE_MODULE", "nexus.core_rpc")
    os.execve(
        str(binary),
        [str(binary), "--workspace", str(Path.cwd())],
        env,
    )
    return True, None  # pragma: no cover - os.execve does not return


def main() -> None:
    """Launch FORGE with no arguments; retain the Python CLI for headless use."""
    if len(sys.argv) == 1:
        launched, error = _launch_forge_ui()
        if launched:  # pragma: no cover - os.execve does not return
            return
        if error:
            print(error, file=sys.stderr)
            raise SystemExit(78)
        # Wheel-only/development fallback when no native component exists.
        from nexus.tui import run_tui

        run_tui()
        return
    from nexus.cli import app

    app()
