from __future__ import annotations

from typing import Any

from nexus.exceptions import ValidationError


def normalise_action(raw: dict[str, Any], *, default_focus: str | None = None) -> dict[str, Any]:
    """Accept protocol-v2 responses while enriching them for cognitive-core v3."""
    if not isinstance(raw, dict):
        raise ValidationError("Model action must be an object")
    action = dict(raw)
    if "action" in action and isinstance(action["action"], dict):
        nested = action["action"]
        action_type = str(nested.get("type") or "").lower()
        if action_type == "tool":
            action.setdefault("tool", {
                "name": nested.get("name") or nested.get("tool"),
                "arguments": nested.get("arguments") or {},
            })
        elif action_type == "final":
            action.setdefault("final", nested.get("answer") or nested.get("content") or "")
        elif action_type in {"delegate", "handoff"}:
            action.setdefault("delegate", {
                "agent": nested.get("agent") or nested.get("to") or nested.get("delegateAgent"),
                "reason": nested.get("reason") or nested.get("summary") or "Specialist handoff",
                "workItem": nested.get("workItem") or nested.get("focus"),
            })
    brain = action.get("brain")
    if not isinstance(brain, dict):
        brain = {}
    brain.setdefault("focus", default_focus)
    brain.setdefault("intent", str(action.get("summary") or "Select the next evidence-producing action"))
    if "tool" in action and isinstance(action["tool"], dict):
        name = str(action["tool"].get("name") or "tool")
        brain.setdefault("expected", f"Observed output from {name} advances or falsifies the current work item")
    action["brain"] = brain
    if "delegateAgent" in action and "delegate" not in action:
        action["delegate"] = {
            "agent": action.get("delegateAgent"),
            "reason": action.get("delegateReason") or action.get("summary") or "Specialist handoff",
            "workItem": action.get("workItem") or default_focus,
        }
    if "tool" in action:
        if not isinstance(action["tool"], dict):
            raise ValidationError("tool must be an object")
        action["tool"].setdefault("arguments", {})
    if "delegate" in action:
        if not isinstance(action["delegate"], dict):
            raise ValidationError("delegate must be an object")
        action["delegate"].setdefault("workItem", default_focus)
        brain.setdefault(
            "expected",
            "The selected specialist accepts the focused work item without broadening permissions or write scope",
        )
    choices = sum(key in action for key in ("final", "tool", "delegate"))
    if choices == 0:
        raise ValidationError("Model response contained neither final, tool, nor delegate")
    if choices > 1:
        raise ValidationError("Model response must choose exactly one of final, tool, or delegate")
    return action
