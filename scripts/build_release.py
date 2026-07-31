from __future__ import annotations

from pathlib import Path
import hashlib
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT.parent
DISPLAY_VERSION = "0.5.0-alpha.25"
PACKAGE_VERSION = "0.5.0a25"
ZIP_PATH = OUT_DIR / f"nexus-agent-v{DISPLAY_VERSION}.zip"
CHECKSUM_PATH = OUT_DIR / f"nexus-agent-v{DISPLAY_VERSION}.zip.sha256"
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


def allowed(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(part in EXCLUDE_PARTS or part.endswith(".egg-info") for part in relative.parts):
        return False
    if path.name in EXCLUDE_NAMES or path.suffix in {".pyc", ".pyo"}:
        return False
    return path.is_file()


if ZIP_PATH.exists():
    ZIP_PATH.unlink()

with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(ROOT.rglob("*")):
        if allowed(path):
            archive.write(path, Path("nexus-agent") / path.relative_to(ROOT))

checksum = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
CHECKSUM_PATH.write_text(f"{checksum}  {ZIP_PATH.name}\n", encoding="utf-8")

if WHEEL_SOURCE.exists():
    shutil.copy2(WHEEL_SOURCE, WHEEL_DEST)

print(ZIP_PATH)
print(CHECKSUM_PATH)
print(WHEEL_DEST if WHEEL_DEST.exists() else "wheel missing")
print(checksum)
