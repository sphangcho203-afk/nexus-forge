from __future__ import annotations

from pathlib import Path
import sys
import hashlib
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus import __version__
from nexus.build_info import COMPONENT_CONTRACT, PROTOCOL_VERSION
from nexus.component_integrity import COMMAND_SCHEMA

OUT_DIR = ROOT.parent
DISPLAY_VERSION = "0.5.0-alpha.34"
PACKAGE_VERSION = "0.5.0a34"
RELEASE_REVISION = "r2"
ZIP_PATH = OUT_DIR / f"nexus-agent-v{DISPLAY_VERSION}-{RELEASE_REVISION}.zip"
CHECKSUM_PATH = OUT_DIR / f"nexus-agent-v{DISPLAY_VERSION}-{RELEASE_REVISION}.zip.sha256"
WHEEL_SOURCE = ROOT / "dist" / f"nexus_termux_agent-{PACKAGE_VERSION}-py3-none-any.whl"
WHEEL_DEST = OUT_DIR / WHEEL_SOURCE.name

EXCLUDE_PARTS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
    ".nexus",
}
EXCLUDE_NAMES = {".env", "auth.json", "nexus.db", "debug.log"}
REQUIRED_BINARIES = (
    "nexus-ui-android-arm64",
    "nexus-ui-linux-amd64",
    "nexus-ui-linux-arm64",
    "nexus-ui-darwin-amd64",
    "nexus-ui-darwin-arm64",
    "nexus-ui-windows-amd64.exe",
    "nexus-ui-windows-arm64.exe",
)


def allowed(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(part in EXCLUDE_PARTS or part.endswith(".egg-info") for part in relative.parts):
        return False
    if path.name in EXCLUDE_NAMES or path.suffix in {".pyc", ".pyo"}:
        return False
    return path.is_file()


def require_release_inputs() -> None:
    if __version__ != DISPLAY_VERSION:
        raise SystemExit(f"Python release mismatch: {__version__} != {DISPLAY_VERSION}")
    if PROTOCOL_VERSION != "1.2" or COMPONENT_CONTRACT != "nexus-component-contract-v11":
        raise SystemExit("Protocol/component identity is not Alpha.34")
    if not WHEEL_SOURCE.is_file():
        raise SystemExit(f"Missing release wheel: {WHEEL_SOURCE}")
    missing = [name for name in REQUIRED_BINARIES if not (ROOT / "bin" / name).is_file()]
    if missing:
        raise SystemExit(f"Missing native release binaries: {missing}")
    completed = subprocess.run(
        [str(ROOT / "bin" / "nexus-ui-linux-amd64"), "--version"],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    if completed.returncode != 0 or completed.stdout.strip() != DISPLAY_VERSION:
        raise SystemExit("Linux native release marker does not match Alpha.34")


def build_archive() -> tuple[int, str]:
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    entries: set[str] = set()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not allowed(path):
                continue
            destination = str(Path("nexus-agent") / path.relative_to(ROOT))
            if destination in entries:
                raise SystemExit(f"Duplicate release path: {destination}")
            entries.add(destination)
            archive.write(path, destination)
    with zipfile.ZipFile(ZIP_PATH) as archive:
        bad = archive.testzip()
        if bad:
            raise SystemExit(f"Release ZIP CRC failure: {bad}")
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise SystemExit("Release ZIP contains duplicate entries")
        forbidden = [
            name for name in archive.namelist()
            if "__pycache__" in Path(name).parts
            or ".pytest_cache" in Path(name).parts
            or name.endswith((".pyc", ".pyo"))
        ]
        if forbidden:
            raise SystemExit(f"Release ZIP contains generated cache files: {forbidden[:5]}")
    checksum = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    return len(entries), checksum


require_release_inputs()
entry_count, checksum = build_archive()
CHECKSUM_PATH.write_text(f"{checksum}  {ZIP_PATH.name}\n", encoding="utf-8")
shutil.copy2(WHEEL_SOURCE, WHEEL_DEST)

print(ZIP_PATH)
print(CHECKSUM_PATH)
print(WHEEL_DEST)
print(f"entries={entry_count}")
print(f"commandSchema={COMMAND_SCHEMA}")
print(checksum)
