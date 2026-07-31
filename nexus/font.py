from __future__ import annotations

import hashlib
from importlib.resources import as_file, files
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any


FONT_NAME = "JetBrains Mono Medium"
FONT_RESOURCE = "assets/fonts/JetBrainsMono-Medium.ttf"


def _paths(home: Path | None = None) -> tuple[Path, Path]:
    root = home or Path.home()
    termux = root / ".termux"
    return termux / "font.ttf", termux / "font.ttf.nexus-backup"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bundled_font_path():
    return files("nexus").joinpath(FONT_RESOURCE)


def status(home: Path | None = None) -> dict[str, Any]:
    target, backup = _paths(home)
    with as_file(bundled_font_path()) as source:
        bundled_hash = _sha256(source)
    active_hash = _sha256(target) if target.exists() else ""
    return {
        "font": FONT_NAME,
        "path": str(target),
        "installed": bool(active_hash and active_hash == bundled_hash),
        "customFontPresent": target.exists(),
        "backupPresent": backup.exists(),
        "bundledSha256": bundled_hash,
        "activeSha256": active_hash,
    }


def install(home: Path | None = None) -> dict[str, Any]:
    target, backup = _paths(home)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.exists() and not backup.exists():
        shutil.copy2(target, backup)
        os.chmod(backup, 0o600)
    with as_file(bundled_font_path()) as source:
        temp = target.with_suffix(".ttf.nexus-tmp")
        shutil.copyfile(source, temp)
        os.chmod(temp, 0o600)
        os.replace(temp, target)
    _reload_termux()
    return status(home)


def restore(home: Path | None = None) -> dict[str, Any]:
    target, backup = _paths(home)
    if not backup.exists():
        raise FileNotFoundError("No pre-NEXUS Termux font backup exists.")
    os.replace(backup, target)
    os.chmod(target, 0o600)
    _reload_termux()
    return status(home)


def _reload_termux() -> None:
    command = shutil.which("termux-reload-settings")
    if command:
        subprocess.run([command], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
