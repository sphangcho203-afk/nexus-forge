from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from pathlib import Path
import platform
import subprocess
import sys
from typing import Iterable

from nexus import __version__
from nexus.component_integrity import COMMAND_SCHEMA, COMPONENT_CONTRACT
from nexus.build_info import PROTOCOL_VERSION


@dataclass(frozen=True, slots=True)
class NativeComponent:
    path: str
    exists: bool
    executable: bool
    version: str
    matches_core: bool
    source: str


@dataclass(frozen=True, slots=True)
class ComponentReport:
    core_version: str
    protocol_version: str
    command_schema: str
    component_contract: str
    active_native: str | None
    status: str
    native_candidates: tuple[NativeComponent, ...]

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["native_candidates"] = [asdict(item) for item in self.native_candidates]
        return payload


def candidate_ui_binaries() -> list[tuple[Path, str]]:
    candidates: list[tuple[Path, str]] = []
    explicit = os.getenv("NEXUS_UI_BINARY")
    if explicit:
        candidates.append((Path(explicit).expanduser(), "environment"))

    system = platform.system().lower()
    machine = platform.machine().lower()
    executable_name = "nexus-ui.exe" if system == "windows" else "nexus-ui"

    # The runtime-coupled binary is authoritative.  Because it lives inside the
    # active versioned virtual environment, switching the runtime also switches
    # the interface and prevents partial upgrades.
    candidates.append((Path(sys.prefix) / "libexec" / executable_name, "active-runtime"))
    candidates.append((Path.home() / ".nexus" / "bin" / executable_name, "compatibility"))

    project_root = Path(__file__).resolve().parents[1]
    architecture = "arm64" if machine in {"aarch64", "arm64"} else "amd64" if machine in {"x86_64", "amd64"} else ""
    if system == "windows" and architecture:
        candidates.append((project_root / "bin" / f"nexus-ui-windows-{architecture}.exe", "project"))
    elif system == "darwin" and architecture:
        candidates.append((project_root / "bin" / f"nexus-ui-darwin-{architecture}", "project"))
    elif architecture == "arm64":
        if os.getenv("TERMUX_VERSION") or "/com.termux/" in sys.prefix:
            candidates.append((project_root / "bin" / "nexus-ui-android-arm64", "project"))
        candidates.append((project_root / "bin" / "nexus-ui-linux-arm64", "project"))
    elif architecture == "amd64":
        candidates.append((project_root / "bin" / "nexus-ui-linux-amd64", "project"))

    unique: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for path, source in candidates:
        key = str(path.resolve(strict=False))
        if key in seen:
            continue
        seen.add(key)
        unique.append((path, source))
    return unique


def probe_native(path: Path, source: str) -> NativeComponent:
    exists = path.is_file()
    executable = exists and os.access(path, os.X_OK)
    version = ""
    if executable:
        try:
            completed = subprocess.run(
                [str(path), "--version"],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
            if completed.returncode == 0:
                version = completed.stdout.strip().splitlines()[0] if completed.stdout.strip() else ""
        except (OSError, subprocess.SubprocessError):
            version = ""
    return NativeComponent(
        path=str(path),
        exists=exists,
        executable=executable,
        version=version,
        matches_core=version == __version__,
        source=source,
    )


def component_report(candidates: Iterable[tuple[Path, str]] | None = None) -> ComponentReport:
    selected = candidate_ui_binaries() if candidates is None else candidates
    native = tuple(probe_native(path, source) for path, source in selected)
    active = next((item.path for item in native if item.matches_core), None)
    any_usable = any(item.executable for item in native)
    status = "verified" if active else ("mismatch" if any_usable else "python-only")
    return ComponentReport(
        core_version=__version__,
        protocol_version=PROTOCOL_VERSION,
        command_schema=COMMAND_SCHEMA,
        component_contract=COMPONENT_CONTRACT,
        active_native=active,
        status=status,
        native_candidates=native,
    )


def matching_ui_binary() -> tuple[Path | None, ComponentReport]:
    report = component_report()
    if report.active_native:
        return Path(report.active_native), report
    return None, report
