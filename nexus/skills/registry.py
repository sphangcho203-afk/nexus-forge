from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
from typing import Any


SKILL_PROTOCOL = "NEXUS_SKILL_V2"
_SKILL_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$")
_ALLOWED_PERMISSIONS = {
    "read_workspace",
    "write_workspace",
    "execute_tests",
    "execute_shell",
    "network_access",
    "manage_checkpoints",
    "read_system",
}
_ALLOWED_PLATFORMS = {"android", "linux", "darwin", "windows"}
_ALLOWED_RISKS = {"read_only", "workspace_write", "system_change"}


@dataclass(slots=True, frozen=True)
class SkillStep:
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    continue_on_error: bool = False
    label: str = ""

    def __post_init__(self) -> None:
        if not self.tool.strip():
            raise ValueError("Skill steps require a tool name")

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "arguments": dict(self.arguments),
            "continueOnError": self.continue_on_error,
            "label": self.label,
        }


@dataclass(slots=True, frozen=True)
class SkillBudget:
    max_steps: int = 32
    max_output_bytes: int = 250_000

    def __post_init__(self) -> None:
        if self.max_steps < 1 or self.max_steps > 256:
            raise ValueError("Skill max_steps must be between 1 and 256")
        if self.max_output_bytes < 1_000 or self.max_output_bytes > 10_000_000:
            raise ValueError("Skill max_output_bytes must be between 1000 and 10000000")

    def to_dict(self) -> dict[str, int]:
        return {"maxSteps": self.max_steps, "maxOutputBytes": self.max_output_bytes}


@dataclass(slots=True, frozen=True)
class SkillManifest:
    id: str
    name: str
    description: str
    version: str
    steps: tuple[SkillStep, ...]
    permissions: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ("android", "linux", "darwin", "windows")
    author: str = "NEXUS FORGE"
    capabilities: tuple[str, ...] = ()
    risk: str = "read_only"
    budget: SkillBudget = field(default_factory=SkillBudget)
    minimum_nexus_version: str = "0.5.0-alpha.34"
    source: str = "builtin"

    def __post_init__(self) -> None:
        if not _SKILL_ID.fullmatch(self.id):
            raise ValueError(f"Invalid skill id: {self.id}")
        if not self.name.strip():
            raise ValueError("A skill requires a display name")
        if not _VERSION.fullmatch(self.version):
            raise ValueError(f"Invalid skill version: {self.version}")
        if not self.steps:
            raise ValueError("A skill must contain at least one step")
        if len(self.steps) > self.budget.max_steps:
            raise ValueError("Skill step count exceeds its declared budget")
        unknown_permissions = sorted(set(self.permissions) - _ALLOWED_PERMISSIONS)
        if unknown_permissions:
            raise ValueError(f"Unknown skill permissions: {unknown_permissions}")
        unknown_platforms = sorted(set(self.platforms) - _ALLOWED_PLATFORMS)
        if unknown_platforms:
            raise ValueError(f"Unknown skill platforms: {unknown_platforms}")
        if self.risk not in _ALLOWED_RISKS:
            raise ValueError(f"Invalid skill risk: {self.risk}")
        if self.risk == "workspace_write" and "write_workspace" not in self.permissions:
            raise ValueError("Workspace-writing skills must declare write_workspace")
        if self.risk == "system_change" and "execute_shell" not in self.permissions:
            raise ValueError("System-changing skills must declare execute_shell")

    @property
    def fingerprint(self) -> str:
        raw = json.dumps(self._payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "skill_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

    def _payload(self) -> dict[str, Any]:
        return {
            "protocol": SKILL_PROTOCOL,
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "steps": [step.to_dict() for step in self.steps],
            "permissions": list(self.permissions),
            "platforms": list(self.platforms),
            "author": self.author,
            "capabilities": list(self.capabilities),
            "risk": self.risk,
            "budget": self.budget.to_dict(),
            "minimumNexusVersion": self.minimum_nexus_version,
            "source": self.source,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self._payload(), "fingerprint": self.fingerprint}


class SkillRegistry:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = Path(directory).expanduser() if directory else None
        self._skills: dict[str, SkillManifest] = {}
        for manifest in builtin_skills():
            self.register(manifest)
        if self.directory and self.directory.exists():
            self.load_directory(self.directory)

    def register(self, manifest: SkillManifest) -> None:
        if manifest.id in self._skills:
            raise ValueError(f"Duplicate skill: {manifest.id}")
        self._skills[manifest.id] = manifest

    def list(self) -> list[SkillManifest]:
        return sorted(self._skills.values(), key=lambda item: item.id)

    def get(self, skill_id: str) -> SkillManifest:
        try:
            return self._skills[skill_id]
        except KeyError as exc:
            raise KeyError(f"Unknown skill: {skill_id}") from exc

    def load_directory(self, directory: Path) -> None:
        for path in sorted(directory.glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            steps = tuple(
                SkillStep(
                    tool=str(row["tool"]),
                    arguments=dict(row.get("arguments") or {}),
                    continue_on_error=bool(row.get("continueOnError", False)),
                    label=str(row.get("label") or ""),
                )
                for row in raw.get("steps", [])
            )
            budget_raw = dict(raw.get("budget") or {})
            self.register(SkillManifest(
                id=str(raw["id"]),
                name=str(raw.get("name") or raw["id"]),
                description=str(raw.get("description") or ""),
                version=str(raw.get("version") or "1.0.0"),
                steps=steps,
                permissions=tuple(str(item) for item in raw.get("permissions", [])),
                platforms=tuple(str(item) for item in raw.get("platforms", ["android", "linux", "darwin", "windows"])),
                author=str(raw.get("author") or "community"),
                capabilities=tuple(str(item) for item in raw.get("capabilities", [])),
                risk=str(raw.get("risk") or "read_only"),
                budget=SkillBudget(
                    max_steps=int(budget_raw.get("maxSteps", budget_raw.get("max_steps", 32)) or 32),
                    max_output_bytes=int(budget_raw.get("maxOutputBytes", budget_raw.get("max_output_bytes", 250_000)) or 250_000),
                ),
                minimum_nexus_version=str(raw.get("minimumNexusVersion") or "0.5.0-alpha.34"),
                source=str(path),
            ))


def builtin_skills() -> tuple[SkillManifest, ...]:
    return (
        SkillManifest(
            id="repository-audit",
            name="Repository Audit",
            description="Map the repository, inspect Git state, dependencies, permissions, and defensive security signals.",
            version="2.0.0",
            permissions=("read_workspace",),
            capabilities=("repository-map", "dependency-inventory", "defensive-audit"),
            budget=SkillBudget(max_steps=8, max_output_bytes=500_000),
            steps=(
                SkillStep("repository_map", {"max_files": 1000}, label="Map repository"),
                SkillStep("git_status", {}, label="Inspect Git state"),
                SkillStep("dependency_inventory", {}, label="Inventory dependencies"),
                SkillStep("workspace_permissions", {"max_files": 5000}, label="Inspect workspace permissions"),
                SkillStep("security_audit", {"max_files": 2500, "include_secrets": True}, label="Run defensive audit"),
            ),
        ),
        SkillManifest(
            id="release-readiness",
            name="Release Readiness",
            description="Inspect repository state, dependencies, tests, and packaging evidence before a release.",
            version="2.0.0",
            permissions=("read_workspace", "execute_tests", "execute_shell"),
            capabilities=("release-audit", "test-execution"),
            budget=SkillBudget(max_steps=8, max_output_bytes=750_000),
            steps=(
                SkillStep("git_status", {}, label="Inspect release tree"),
                SkillStep("git_diff", {}, label="Review release changes"),
                SkillStep("dependency_inventory", {}, label="Inventory dependencies"),
                SkillStep("shell", {"command": ["python", "-m", "pytest", "-q"], "timeout": 120}, label="Run test suite"),
            ),
        ),
    )
