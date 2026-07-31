from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any


_SKILL_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


@dataclass(slots=True, frozen=True)
class SkillStep:
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    continue_on_error: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "arguments": dict(self.arguments),
            "continueOnError": self.continue_on_error,
        }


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

    def __post_init__(self) -> None:
        if not _SKILL_ID.fullmatch(self.id):
            raise ValueError(f"Invalid skill id: {self.id}")
        if not self.steps:
            raise ValueError("A skill must contain at least one step")

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": "NEXUS_SKILL_V1",
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "steps": [step.to_dict() for step in self.steps],
            "permissions": list(self.permissions),
            "platforms": list(self.platforms),
            "author": self.author,
        }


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
                )
                for row in raw.get("steps", [])
            )
            self.register(SkillManifest(
                id=str(raw["id"]),
                name=str(raw.get("name") or raw["id"]),
                description=str(raw.get("description") or ""),
                version=str(raw.get("version") or "1.0.0"),
                steps=steps,
                permissions=tuple(str(item) for item in raw.get("permissions", [])),
                platforms=tuple(str(item) for item in raw.get("platforms", ["android", "linux", "darwin", "windows"])),
                author=str(raw.get("author") or "community"),
            ))


def builtin_skills() -> tuple[SkillManifest, ...]:
    return (
        SkillManifest(
            id="repository-audit",
            name="Repository Audit",
            description="Map the repository, inspect Git state, dependencies, permissions, and defensive security signals.",
            version="1.0.0",
            permissions=("read_workspace",),
            steps=(
                SkillStep("repository_map", {"max_files": 1000}),
                SkillStep("git_status", {}),
                SkillStep("dependency_inventory", {}),
                SkillStep("workspace_permissions", {"max_files": 5000}),
                SkillStep("security_audit", {"max_files": 2500, "include_secrets": True}),
            ),
        ),
        SkillManifest(
            id="release-readiness",
            name="Release Readiness",
            description="Inspect repository state, dependencies, tests, and packaging evidence before a release.",
            version="1.0.0",
            permissions=("read_workspace", "execute_tests"),
            steps=(
                SkillStep("git_status", {}),
                SkillStep("git_diff", {}),
                SkillStep("dependency_inventory", {}),
                SkillStep("shell", {"command": ["python", "-m", "pytest", "-q"], "timeout": 120}),
            ),
        ),
    )
