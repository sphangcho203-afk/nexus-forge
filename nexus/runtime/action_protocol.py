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
    brain = action.get("brain")
    if not isinstance(brain, dict):
        brain = {}
    brain.setdefault("focus", default_focus)
    brain.setdefault("intent", str(action.get("summary") or "Select the next evidence-producing action"))
    if "tool" in action and isinstance(action["tool"], dict):
        name = str(action["tool"].get("name") or "tool")
        brain.setdefault("expected", f"Observed output from {name} advances or falsifies the current work item")
    action["brain"] = brain
    if "tool" in action:
        if not isinstance(action["tool"], dict):
            raise ValidationError("tool must be an object")
        action["tool"].setdefault("arguments", {})
    if "final" not in action and "tool" not in action:
        raise ValidationError("Model response contained neither final nor tool")
    return action
