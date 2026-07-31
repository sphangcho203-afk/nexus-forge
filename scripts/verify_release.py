#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus import __version__
from nexus.build_info import COMPONENT_CONTRACT, PROTOCOL_VERSION
from nexus.tui.commands import COMMAND_SPECS

EXPECTED_VERSION = "0.5.0-alpha.34"
EXPECTED_PACKAGE = "0.5.0a34"
EXPECTED_CONTRACT = "nexus-component-contract-v11"
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
SECRET_PATTERNS = {
    "OpenAI-style key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    "GitHub token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{25,}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".woff", ".ttf", ".whl", ".zip", ".exe"}
SKIP_PARTS = {".git", ".pytest_cache", "__pycache__", "dist", "build"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def validate_identity(errors: list[str]) -> None:
    require(__version__ == EXPECTED_VERSION, f"core version {__version__} != {EXPECTED_VERSION}", errors)
    require(PROTOCOL_VERSION == "1.2", f"protocol {PROTOCOL_VERSION} != 1.2", errors)
    require(COMPONENT_CONTRACT == EXPECTED_CONTRACT, f"component contract {COMPONENT_CONTRACT} != {EXPECTED_CONTRACT}", errors)
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    require(f'version = "{EXPECTED_PACKAGE}"' in pyproject, "pyproject package version is stale", errors)


def validate_media(errors: list[str]) -> None:
    actual = ROOT / "docs/assets/actual/alpha34"
    manifest_path = actual / "manifest.json"
    require(manifest_path.is_file(), "actual media manifest is missing", errors)
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("version") == EXPECTED_VERSION, "actual media manifest version is stale", errors)
    captures = manifest.get("captures", [])
    require(len(captures) >= 8, "actual media manifest has fewer than eight captures", errors)
    for entry in captures:
        name = entry.get("name", "")
        require(entry.get("actual") is True, f"{name} is not classified as actual", errors)
        require(entry.get("version") == EXPECTED_VERSION, f"{name} has stale version metadata", errors)
        for suffix, field in ((".ansi", "ansi_sha256"), (".png", "png_sha256")):
            path = actual / f"{name}{suffix}"
            require(path.is_file(), f"missing media file {path.relative_to(ROOT)}", errors)
            if path.is_file():
                require(digest(path) == entry.get(field), f"hash mismatch for {path.relative_to(ROOT)}", errors)

    brand_manifest = ROOT / "docs/assets/brand/manifest.json"
    require(brand_manifest.is_file(), "brand manifest is missing", errors)
    if brand_manifest.is_file():
        brand = json.loads(brand_manifest.read_text(encoding="utf-8"))
        require(brand.get("release") == EXPECTED_VERSION, "brand manifest version is stale", errors)
        for relative, expected in brand.get("files", {}).items():
            path = ROOT / relative
            require(path.is_file(), f"missing brand asset {relative}", errors)
            if path.is_file():
                require(digest(path) == expected, f"brand hash mismatch for {relative}", errors)


def validate_public_commands(errors: list[str]) -> None:
    valid = {spec.name for spec in COMMAND_SPECS}
    actual = ROOT / "docs/assets/actual/alpha34"
    for path in actual.glob("*.ansi"):
        plain = ANSI_ESCAPE.sub("", path.read_text(encoding="utf-8", errors="ignore"))
        displayed = set(re.findall(r"(?<![\w/])/[a-z][a-z0-9-]*", plain))
        unknown = sorted(displayed - valid)
        require(not unknown, f"{path.name} advertises unknown commands: {unknown}", errors)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    require("0.5.0-alpha.33" not in readme, "README contains stale Alpha.33 release text", errors)
    require("hero-alpha33" not in readme, "README references stale Alpha.33 hero", errors)
    try:
        deck = readme.split("## Command Deck", 1)[1].split("## System architecture", 1)[0]
    except IndexError:
        errors.append("README Command Deck boundaries are missing")
        return
    documented = {m.group(1) for m in re.finditer(r"^(/[a-z][a-z0-9-]*)", deck, re.MULTILINE)}
    unknown = sorted(documented - valid)
    require(not unknown, f"README advertises unknown commands: {unknown}", errors)


def scan_credentials(errors: list[str]) -> None:
    hits: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_PARTS for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES or path.name.startswith("nexus-ui-") or path.name.startswith("nexus-render-"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                hits.append(f"{label}: {path.relative_to(ROOT)}")
    require(not hits, "credential-shaped material found: " + "; ".join(hits), errors)


def validate_archive(path: Path, errors: list[str]) -> dict[str, object]:
    stats: dict[str, object] = {"path": str(path), "entries": 0, "sha256": ""}
    require(path.is_file(), f"release archive is missing: {path}", errors)
    if not path.is_file():
        return stats
    stats["sha256"] = digest(path)
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        stats["entries"] = len(names)
        require(archive.testzip() is None, "release archive failed CRC validation", errors)
        require(len(names) == len(set(names)), "release archive contains duplicate paths", errors)
        for name in names:
            pure = PurePosixPath(name)
            require(not pure.is_absolute(), f"absolute archive path: {name}", errors)
            require(".." not in pure.parts, f"archive traversal path: {name}", errors)
        required = {
            "nexus-agent/README.md",
            "nexus-agent/RELEASE_NOTES.md",
            "nexus-agent/wheels/nexus_termux_agent-0.5.0a34-py3-none-any.whl",
            "nexus-agent/bin/nexus-ui-android-arm64",
            "nexus-agent/docs/assets/actual/alpha34/manifest.json",
            "nexus-agent/docs/assets/brand/nexi-avatar.png",
        }
        missing = sorted(required - set(names))
        require(not missing, f"release archive missing required entries: {missing}", errors)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify NEXUS Alpha.34 source and release integrity")
    parser.add_argument("--zip", type=Path, help="release ZIP to verify")
    parser.add_argument("--source-only", action="store_true", help="verify source/public contracts without an archive")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    errors: list[str] = []
    validate_identity(errors)
    validate_media(errors)
    validate_public_commands(errors)
    scan_credentials(errors)
    archive_stats: dict[str, object] | None = None
    if args.zip:
        archive_stats = validate_archive(args.zip, errors)

    result = {
        "version": EXPECTED_VERSION,
        "status": "pass" if not errors else "fail",
        "checks": {
            "identity": "pass" if not any("version" in e or "contract" in e or "protocol" in e for e in errors) else "fail",
            "media": "pass" if not any("media" in e or "hash mismatch" in e or "brand" in e for e in errors) else "fail",
            "commands": "pass" if not any("command" in e.lower() for e in errors) else "fail",
            "credentials": "pass" if not any("credential" in e.lower() for e in errors) else "fail",
            "archive": "not-run" if archive_stats is None else ("pass" if not any("archive" in e for e in errors) else "fail"),
        },
        "archive": archive_stats,
        "errors": errors,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"NEXUS release integrity: {result['status'].upper()}")
        for name, status in result["checks"].items():
            print(f"- {name}: {status}")
        if archive_stats:
            print(f"- archive entries: {archive_stats['entries']}")
            print(f"- archive sha256: {archive_stats['sha256']}")
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
