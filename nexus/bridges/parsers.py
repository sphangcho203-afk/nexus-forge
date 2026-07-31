from __future__ import annotations

import json
import re
from typing import Any


_SESSION_KEYS = (
    "session_id",
    "sessionId",
    "thread_id",
    "threadId",
    "chat_id",
    "chatId",
    "conversation_id",
)
_SESSION_PATTERN = re.compile(
    r"(?:session|thread|chat)(?:[_ -]?id)?\s*[:=]\s*([A-Za-z0-9_.:-]{6,})",
    re.IGNORECASE,
)
_INTERNAL_TOKENS = ("reasoning", "thinking", "chain_of_thought", "analysis_delta")
_ACTIVITY_TOKENS = (
    "tool",
    "command",
    "file",
    "patch",
    "mcp",
    "shell",
    "web_search",
)


def _find_value(value: Any, keys: tuple[str, ...]) -> str | None:
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        for child in value.values():
            found = _find_value(child, keys)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_value(child, keys)
            if found:
                return found
    return None


def _event_type(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    for key in ("type", "event", "kind", "subtype", "method"):
        candidate = value.get(key)
        if isinstance(candidate, str):
            return candidate.lower()
    return ""


def _looks_internal(label: str) -> bool:
    lowered = label.lower()
    return any(token in lowered for token in _INTERNAL_TOKENS)


def _contains_internal_event(value: Any) -> bool:
    if isinstance(value, dict):
        for key in ("type", "event", "kind", "subtype", "method"):
            candidate = value.get(key)
            if isinstance(candidate, str) and _looks_internal(candidate):
                return True
        return any(_contains_internal_event(child) for child in value.values())
    if isinstance(value, list):
        return any(_contains_internal_event(child) for child in value)
    return False


def _content_text(value: Any) -> str | None:
    """Extract assistant text from common Codex/Claude/Cursor event shapes.

    This intentionally ignores generic tool-result ``content`` values. Callers
    invoke it only after an event has been classified as assistant/final output.
    """
    if isinstance(value, str):
        return value if value else None
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "").lower()
            if _looks_internal(item_type):
                continue
            if item_type in {"text", "output_text", "assistant_text"}:
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts) or None
    if isinstance(value, dict):
        # Claude/Cursor assistant envelope.
        message = value.get("message")
        if isinstance(message, dict):
            role = str(message.get("role") or "").lower()
            if role in {"assistant", ""}:
                found = _content_text(message.get("content"))
                if found:
                    return found
        # Anthropic stream_event wraps the actual event one level deeper.
        nested_event = value.get("event")
        if isinstance(nested_event, dict):
            found = _content_text(nested_event)
            if found:
                return found
        # Anthropic stream_event content_block_delta envelope.
        delta = value.get("delta")
        if isinstance(delta, dict):
            delta_type = str(delta.get("type") or "").lower()
            if not _looks_internal(delta_type):
                text = delta.get("text")
                if isinstance(text, str) and text:
                    return text
        # Codex exec item.completed agent_message envelope.
        item = value.get("item")
        if isinstance(item, dict):
            item_type = str(item.get("type") or "").lower()
            if item_type in {"agent_message", "assistant_message", "message"}:
                for key in ("text", "content", "output_text"):
                    found = _content_text(item.get(key))
                    if found:
                        return found
        for key in ("result", "output_text", "final", "assistant_text"):
            found = _content_text(value.get(key))
            if found:
                return found
    return None


def _activity_type(value: Any, event_type: str) -> str:
    labels = [event_type]
    if isinstance(value, dict):
        for container_key in ("item", "tool_call", "toolCall"):
            child = value.get(container_key)
            if isinstance(child, dict):
                for key in ("type", "kind", "name"):
                    candidate = child.get(key)
                    if isinstance(candidate, str):
                        labels.append(candidate.lower())
                # Cursor tool_call uses a single typed key such as readToolCall.
                labels.extend(str(key).lower() for key in child.keys())
    return " ".join(labels)


def _activity_label(value: Any, event_type: str) -> str:
    if isinstance(value, dict):
        item = value.get("item")
        if isinstance(item, dict):
            item_type = str(item.get("type") or "activity").replace("_", " ")
            detail = _find_value(item, ("command", "path", "name", "title", "query"))
            return f"{item_type}: {detail}" if detail else item_type
        tool_call = value.get("tool_call") or value.get("toolCall")
        if isinstance(tool_call, dict) and tool_call:
            name = str(next(iter(tool_call))).replace("ToolCall", "").replace("_", " ")
            detail = _find_value(tool_call, ("path", "command", "name", "query"))
            return f"{name}: {detail}" if detail else name
    return _find_value(value, ("name", "tool_name", "command", "path", "title")) or event_type or "activity"


def parse_bridge_line(line: str) -> dict[str, Any]:
    """Parse one external-agent output line without exposing private reasoning.

    Returned text events include a mode:
    ``delta`` for incremental assistant text, ``message`` for a complete agent
    message, and ``final`` for an authoritative terminal result.
    """
    stripped = line.strip()
    if not stripped:
        return {"kind": "empty"}
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        match = _SESSION_PATTERN.search(stripped)
        if match:
            # Session footer lines are metadata, not assistant prose.
            if stripped.lower().lstrip().startswith(("session:", "session id:", "thread:", "chat:")):
                return {"kind": "meta", "session_id": match.group(1), "event": "session"}
            return {"kind": "text", "mode": "message", "text": stripped, "session_id": match.group(1)}
        return {"kind": "text", "mode": "message", "text": stripped}

    event_type = _event_type(value)
    session_id = _find_value(value, _SESSION_KEYS)
    if _looks_internal(event_type) or _contains_internal_event(value):
        return {"kind": "internal", "event": event_type, "session_id": session_id}

    activity_type = _activity_type(value, event_type)
    if any(token in activity_type for token in _ACTIVITY_TOKENS):
        status = _find_value(value, ("status", "state", "subtype")) or (
            "done" if "completed" in event_type else "running"
        )
        return {
            "kind": "activity",
            "event": event_type,
            "label": _activity_label(value, event_type),
            "status": status,
            "session_id": session_id,
        }

    text = _content_text(value)
    if text:
        # Terminal result events are authoritative and should replace any
        # accumulated deltas rather than being displayed twice.
        if event_type in {"result", "turn.completed", "turn/completed"}:
            mode = "final"
        elif event_type == "assistant":
            mode = "delta"
        elif event_type == "stream_event":
            mode = "delta"
        else:
            mode = "message"
        return {
            "kind": "text",
            "mode": mode,
            "text": text,
            "event": event_type,
            "session_id": session_id,
        }
    return {"kind": "meta", "event": event_type, "session_id": session_id}
