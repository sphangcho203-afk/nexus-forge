from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from nexus.skills.registry import SkillManifest
from nexus.tools.registry import ToolRegistry


SkillEvent = Callable[[str, dict[str, Any]], None | Awaitable[None]]


@dataclass(slots=True)
class SkillRunResult:
    skill_id: str
    ok: bool
    steps: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "skillId": self.skill_id,
            "ok": self.ok,
            "steps": [dict(item) for item in self.steps],
        }


class SkillRunner:
    def __init__(self, tools: ToolRegistry) -> None:
        self.tools = tools

    async def run(
        self,
        manifest: SkillManifest,
        *,
        auto_approve: bool = False,
        on_event: SkillEvent | None = None,
    ) -> SkillRunResult:
        rows: list[dict[str, Any]] = []
        overall = True
        for index, step in enumerate(manifest.steps, 1):
            if on_event is not None:
                value = on_event("skill.step.started", {
                    "skillId": manifest.id,
                    "index": index,
                    "tool": step.tool,
                    "arguments": dict(step.arguments),
                })
                if hasattr(value, "__await__"):
                    await value  # type: ignore[misc]
            result = await self.tools.execute(step.tool, dict(step.arguments), auto_approve=auto_approve)
            row = {
                "index": index,
                "tool": step.tool,
                "arguments": dict(step.arguments),
                "ok": result.ok,
                "output": result.output[:30_000],
                "metadata": dict(result.metadata or {}),
            }
            rows.append(row)
            if on_event is not None:
                value = on_event("skill.step.completed", {"skillId": manifest.id, **row})
                if hasattr(value, "__await__"):
                    await value  # type: ignore[misc]
            if not result.ok:
                overall = False
                if not step.continue_on_error:
                    break
        return SkillRunResult(manifest.id, overall, rows)
