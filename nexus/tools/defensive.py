from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import stat
import zipfile
from typing import Any

from nexus.permissions.risk import RiskLevel
from nexus.tools.base import BaseTool, ToolResult
from nexus.utils.paths import resolve_in_workspace


TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt",
    ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml", ".json", ".ini",
    ".env.example", ".md", ".txt", ".xml", ".html", ".css",
}
IGNORE_PARTS = {".git", ".nexus", ".venv", "venv", "node_modules", "dist", "build", "__pycache__"}

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("generic-api-key", re.compile(r"(?i)(?:api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{20,}")),
    ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)

CODE_RISK_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("python-eval", re.compile(r"\beval\s*\("), "Avoid eval on untrusted input."),
    ("python-exec", re.compile(r"\bexec\s*\("), "Audit dynamic code execution."),
    ("shell-true", re.compile(r"shell\s*=\s*True"), "Prefer argument arrays over shell=True."),
    ("unsafe-yaml", re.compile(r"yaml\.load\s*\([^\n]*Loader\s*=\s*yaml\.Loader"), "Use safe_load for untrusted YAML."),
    ("pickle-load", re.compile(r"pickle\.loads?\s*\("), "Never unpickle untrusted data."),
    ("weak-hash", re.compile(r"hashlib\.(?:md5|sha1)\s*\("), "Do not use weak hashes for security decisions."),
    ("chmod-world", re.compile(r"chmod\s+(?:777|666)\b"), "Avoid world-writable permissions."),
)


@dataclass(slots=True)
class Finding:
    severity: str
    rule: str
    path: str
    line: int
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "rule": self.rule,
            "path": self.path,
            "line": self.line,
            "message": self.message,
        }


class HashFileTool(BaseTool):
    name = "hash_file"
    description = "Calculate SHA-256 for a workspace file"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    async def run(self, path: str, **_: Any) -> ToolResult:
        target = resolve_in_workspace(path, self.workspace, protect_secrets=True)
        if not target.is_file():
            return ToolResult(False, f"File not found: {path}")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return ToolResult(True, digest, {"path": str(target.relative_to(self.workspace)), "algorithm": "sha256"})


class SecurityAuditTool(BaseTool):
    """Defensive, local-only source audit. It never scans remote targets."""

    name = "security_audit"
    description = "Run a local defensive source and secret audit inside the workspace"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path, max_bytes: int = 1_000_000) -> None:
        self.workspace = workspace.resolve()
        self.max_bytes = max_bytes

    @property
    def schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "max_files": {"type": "integer"},
                "include_secrets": {"type": "boolean"},
            },
        }

    async def run(self, max_files: int = 1500, include_secrets: bool = True, **_: Any) -> ToolResult:
        findings: list[Finding] = []
        scanned = 0
        for path in sorted(self.workspace.rglob("*")):
            if scanned >= max(1, min(max_files, 10_000)):
                break
            if not path.is_file() or any(part in IGNORE_PARTS for part in path.parts):
                continue
            if path.stat().st_size > self.max_bytes:
                continue
            if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {"Dockerfile", "Makefile", ".env.example"}:
                continue
            scanned += 1
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = str(path.relative_to(self.workspace))
            for line_number, line in enumerate(text.splitlines(), start=1):
                if include_secrets and path.name != ".env.example":
                    for rule, pattern in SECRET_PATTERNS:
                        if pattern.search(line):
                            findings.append(Finding("high", rule, rel, line_number, "Possible committed credential or private key."))
                for rule, pattern, message in CODE_RISK_PATTERNS:
                    if pattern.search(line):
                        findings.append(Finding("medium", rule, rel, line_number, message))
        counts = {"high": 0, "medium": 0, "low": 0}
        for finding in findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        summary = [
            "DEFENSIVE SECURITY AUDIT",
            f"Files scanned: {scanned}",
            f"Findings: {len(findings)} (high {counts['high']}, medium {counts['medium']}, low {counts['low']})",
        ]
        for finding in findings[:80]:
            summary.append(f"[{finding.severity.upper()}] {finding.path}:{finding.line} {finding.rule} — {finding.message}")
        if len(findings) > 80:
            summary.append(f"… {len(findings) - 80} additional findings omitted from display")
        if not findings:
            summary.append("No matching high-signal patterns were found. This is not proof of security.")
        return ToolResult(True, "\n".join(summary), {"scanned": scanned, "counts": counts, "findings": [f.as_dict() for f in findings]})


class BinaryInspectTool(BaseTool):
    """Local metadata inspection for software the user owns or may inspect."""

    name = "binary_inspect"
    description = "Inspect local binary metadata and hashes without executing it"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    async def run(self, path: str, **_: Any) -> ToolResult:
        target = resolve_in_workspace(path, self.workspace, protect_secrets=True)
        if not target.is_file():
            return ToolResult(False, f"File not found: {path}")
        data = target.read_bytes()
        metadata: dict[str, Any] = {
            "path": str(target.relative_to(self.workspace)),
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "magic": data[:16].hex(),
        }
        lines = [f"Path: {metadata['path']}", f"Size: {len(data)} bytes", f"SHA-256: {metadata['sha256']}", f"Magic: {metadata['magic']}"]
        file_cmd = shutil.which("file")
        if file_cmd:
            completed = subprocess.run([file_cmd, "-b", str(target)], capture_output=True, text=True, timeout=10, check=False)
            description = completed.stdout.strip()
            if description:
                metadata["description"] = description
                lines.append("Type: " + description)
        return ToolResult(True, "\n".join(lines), metadata)


class DependencyInventoryTool(BaseTool):
    name = "dependency_inventory"
    description = "Inventory dependency manifests without installing or executing packages"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    async def run(self, **_: Any) -> ToolResult:
        manifests = [
            "pyproject.toml", "requirements.txt", "package.json", "go.mod", "Cargo.toml",
            "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json",
        ]
        found: list[dict[str, Any]] = []
        for name in manifests:
            for path in self.workspace.rglob(name):
                if any(part in IGNORE_PARTS for part in path.parts):
                    continue
                rel = str(path.relative_to(self.workspace))
                entry: dict[str, Any] = {"path": rel, "kind": name}
                if name == "package.json":
                    try:
                        payload = json.loads(path.read_text(encoding="utf-8"))
                        entry["dependencies"] = sorted((payload.get("dependencies") or {}).keys())
                        entry["devDependencies"] = sorted((payload.get("devDependencies") or {}).keys())
                    except (OSError, json.JSONDecodeError):
                        entry["parseError"] = True
                found.append(entry)
        output = "\n".join(f"{row['kind']}: {row['path']}" for row in found) or "No recognised dependency manifests found."
        return ToolResult(True, output, {"count": len(found), "manifests": found})


class WorkspacePermissionAuditTool(BaseTool):
    name = "workspace_permissions"
    description = "Audit local workspace file permissions for world-writable and unexpectedly executable files"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    @property
    def schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {"max_files": {"type": "integer"}},
        }

    async def run(self, max_files: int = 5000, **_: Any) -> ToolResult:
        findings: list[dict[str, Any]] = []
        scanned = 0
        for path in sorted(self.workspace.rglob("*")):
            if scanned >= max(1, min(max_files, 20_000)):
                break
            if not path.is_file() or any(part in IGNORE_PARTS for part in path.parts):
                continue
            scanned += 1
            try:
                mode = path.stat().st_mode
            except OSError:
                continue
            rel = str(path.relative_to(self.workspace))
            if mode & stat.S_IWOTH:
                findings.append({"severity": "high", "path": rel, "issue": "world-writable", "mode": oct(mode & 0o777)})
            elif mode & stat.S_IWGRP:
                findings.append({"severity": "medium", "path": rel, "issue": "group-writable", "mode": oct(mode & 0o777)})
            if mode & stat.S_IXOTH and path.suffix.lower() not in {".sh", ".bash", ".zsh"}:
                findings.append({"severity": "low", "path": rel, "issue": "world-executable", "mode": oct(mode & 0o777)})
        lines = [
            "WORKSPACE PERMISSION AUDIT",
            f"Files scanned: {scanned}",
            f"Findings: {len(findings)}",
        ]
        for finding in findings[:100]:
            lines.append(
                f"[{finding['severity'].upper()}] {finding['path']} — {finding['issue']} ({finding['mode']})"
            )
        if len(findings) > 100:
            lines.append(f"… {len(findings) - 100} additional findings omitted")
        if not findings:
            lines.append("No world-writable or unexpected executable file patterns were found.")
        return ToolResult(True, "\n".join(lines), {"scanned": scanned, "findings": findings})


class LocalListeningPortsTool(BaseTool):
    name = "local_ports"
    description = "List listening TCP/UDP sockets on the local device without scanning external hosts"
    risk = RiskLevel.READ_ONLY

    async def run(self, **_: Any) -> ToolResult:
        command: list[str] | None = None
        if shutil.which("ss"):
            command = ["ss", "-lntu"]
        elif shutil.which("netstat"):
            command = ["netstat", "-lntu"]
        if command is None:
            return ToolResult(
                True,
                "No local socket utility is installed. Install iproute2 for ss or net-tools for netstat.",
                {"available": False},
            )
        completed = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
        output = (completed.stdout + completed.stderr).strip()
        if not output:
            output = "No listening TCP/UDP sockets were reported."
        return ToolResult(
            completed.returncode == 0,
            output,
            {"available": True, "command": command, "exit_code": completed.returncode, "scope": "local-only"},
        )


class ApkMetadataTool(BaseTool):
    name = "apk_metadata"
    description = "Inspect metadata for an authorised local APK without executing or decompiling it"
    risk = RiskLevel.READ_ONLY

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    async def run(self, path: str, **_: Any) -> ToolResult:
        target = resolve_in_workspace(path, self.workspace, protect_secrets=True)
        if not target.is_file():
            return ToolResult(False, f"APK not found: {path}")
        try:
            with zipfile.ZipFile(target) as archive:
                names = archive.namelist()
        except (OSError, zipfile.BadZipFile) as exc:
            return ToolResult(False, f"Not a readable APK/ZIP archive: {exc}")
        dex = sorted(name for name in names if re.fullmatch(r"classes(?:\d+)?\.dex", name))
        native = sorted(name for name in names if name.startswith("lib/") and name.endswith(".so"))
        signatures = sorted(
            name for name in names
            if name.upper().startswith("META-INF/") and name.upper().endswith((".RSA", ".DSA", ".EC", ".SF"))
        )
        metadata = {
            "path": str(target.relative_to(self.workspace)),
            "size": target.stat().st_size,
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "manifest": "AndroidManifest.xml" in names,
            "dex_files": dex,
            "native_libraries": native,
            "signature_entries": signatures,
            "entry_count": len(names),
        }
        lines = [
            "AUTHORISED APK METADATA",
            f"Path: {metadata['path']}",
            f"Size: {metadata['size']} bytes",
            f"SHA-256: {metadata['sha256']}",
            f"Archive entries: {metadata['entry_count']}",
            f"AndroidManifest.xml: {'present' if metadata['manifest'] else 'missing'}",
            f"DEX files: {len(dex)}",
            f"Native libraries: {len(native)}",
            f"Signature entries: {len(signatures)}",
        ]
        return ToolResult(True, "\n".join(lines), metadata)
