from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys

from nexus.components import candidate_ui_binaries, component_report


def _candidate_ui_binaries() -> list[Path]:
    """Compatibility hook used by tests and downstream launch wrappers."""
    return [path for path, _source in candidate_ui_binaries()]


def _restore_terminal() -> None:
    """Return a terminal to a usable state after an abnormal native exit."""
    try:
        sys.stdout.write("\x1b[?1049l\x1b[?25h\x1b[0m")
        sys.stdout.flush()
    except Exception:
        pass
    try:
        subprocess.run(
            ["stty", "sane"],
            check=False,
            stdin=sys.stdin,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
    except Exception:
        pass


def _launch_forge_ui() -> tuple[str, str | None]:
    """Run the native surface and retain a recoverable Python fallback.

    The old launcher replaced itself with ``execve``. That made a native crash a
    terminal dead end. Alpha.32 supervises the native process instead: a normal
    exit stays final, a component mismatch remains blocked, and an unexpected
    native failure opens the Python recovery surface with the same workspace and
    user state.
    """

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
            return "blocked", (
                f"NEXUS component mismatch: Python core {report.core_version}, native interface {versions}. "
                "A mixed release was blocked before startup. Reinstall one complete archive and run `nexus components`."
            )
        return "missing", None

    env = os.environ.copy()
    env.setdefault("NEXUS_CORE_PYTHON", sys.executable)
    env.setdefault("NEXUS_CORE_MODULE", "nexus.core_rpc")
    try:
        completed = subprocess.run(
            [str(binary), "--workspace", str(Path.cwd())],
            env=env,
            check=False,
        )
    except OSError as exc:
        _restore_terminal()
        os.environ["NEXUS_NATIVE_FALLBACK"] = "1"
        os.environ["NEXUS_NATIVE_EXIT_CODE"] = "launch-error"
        return "fallback", f"Native control surface could not start: {exc}. The recovery surface is active."
    expected_interrupts = {
        0,
        128 + signal.SIGINT,
        128 + signal.SIGTERM,
        -signal.SIGINT,
        -signal.SIGTERM,
    }
    if completed.returncode in expected_interrupts:
        return "launched", None

    _restore_terminal()
    os.environ["NEXUS_NATIVE_FALLBACK"] = "1"
    os.environ["NEXUS_NATIVE_EXIT_CODE"] = str(completed.returncode)
    return "fallback", (
        "The native control surface exited unexpectedly. NEXUS opened the recovery surface "
        "instead of leaving the terminal unusable."
    )


def main() -> None:
    """Launch NEXUS with native-first supervision and a safe recovery surface."""
    if len(sys.argv) == 1:
        status, detail = _launch_forge_ui()
        if status == "launched":
            return
        if status == "blocked":
            print(detail, file=sys.stderr)
            raise SystemExit(78)

        from nexus.tui import run_tui

        if detail:
            run_tui(startup_notice=detail)
        else:
            run_tui()
        return
    from nexus.cli import app

    app()
