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
    fingerprint: str = ""
    halted_reason: str = ""
    output_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "skillId": self.skill_id,
            "ok": self.ok,
            "fingerprint": self.fingerprint,
            "haltedReason": self.halted_reason,
            "outputBytes": self.output_bytes,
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
        granted_permissions: set[str] | None = None,
    ) -> SkillRunResult:
        rows: list[dict[str, Any]] = []
        overall = True
        halted_reason = ""
        output_bytes = 0
        granted = set(granted_permissions or manifest.permissions)
        missing_permissions = sorted(set(manifest.permissions) - granted)
        if missing_permissions:
            return SkillRunResult(
                manifest.id,
                False,
                fingerprint=manifest.fingerprint,
                halted_reason=f"Missing declared permissions: {', '.join(missing_permissions)}",
            )
        for index, step in enumerate(manifest.steps, 1):
            if index > manifest.budget.max_steps:
                overall = False
                halted_reason = "Skill step budget exceeded"
                break
            if step.tool not in self.tools.tools:
                overall = False
                halted_reason = f"Skill references an unavailable tool: {step.tool}"
                break
            if on_event is not None:
                value = on_event("skill.step.started", {
                    "skillId": manifest.id,
                    "fingerprint": manifest.fingerprint,
                    "index": index,
                    "label": step.label,
                    "tool": step.tool,
                    "arguments": dict(step.arguments),
                })
                if hasattr(value, "__await__"):
                    await value  # type: ignore[misc]
            result = await self.tools.execute(step.tool, dict(step.arguments), auto_approve=auto_approve)
            encoded_size = len(result.output.encode("utf-8"))
            output_bytes += encoded_size
            row = {
                "index": index,
                "label": step.label,
                "tool": step.tool,
                "arguments": dict(step.arguments),
                "ok": result.ok,
                "output": result.output[:30_000],
                "outputBytes": encoded_size,
                "metadata": dict(result.metadata or {}),
            }
            rows.append(row)
            if on_event is not None:
                value = on_event("skill.step.completed", {"skillId": manifest.id, **row})
                if hasattr(value, "__await__"):
                    await value  # type: ignore[misc]
            if output_bytes > manifest.budget.max_output_bytes:
                overall = False
                halted_reason = "Skill output budget exceeded"
                break
            if not result.ok:
                overall = False
                if not step.continue_on_error:
                    halted_reason = f"Step {index} failed: {step.tool}"
                    break
        return SkillRunResult(
            manifest.id,
            overall,
            rows,
            fingerprint=manifest.fingerprint,
            halted_reason=halted_reason,
            output_bytes=output_bytes,
        )
