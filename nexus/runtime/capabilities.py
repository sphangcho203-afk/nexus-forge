from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from nexus.agents import AgentManifest


CAPABILITY_PROTOCOL = "NEXUS_SPECIALIST_CAPABILITIES_V1"


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    provider: str
    model: str
    tools: bool
    streaming: bool
    vision: bool
    long_context: bool
    local: bool
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "tools": self.tools,
            "streaming": self.streaming,
            "vision": self.vision,
            "long_context": self.long_context,
            "local": self.local,
            "confidence": self.confidence,
        }


def detect_model_capabilities(provider: str, model: str) -> ModelCapabilities:
    p = provider.lower().strip()
    m = model.lower().strip()
    local = p in {"ollama", "lmstudio", "lm-studio"}
    vision_markers = ("vision", "gpt-4o", "gemini", "claude-3", "claude-sonnet", "pixtral", "llava")
    long_markers = ("gemini", "claude", "gpt-4.1", "gpt-5", "qwen", "deepseek", "mistral-large")
    no_tool_markers = ("embedding", "whisper", "tts", "image", "rerank")
    tools = not any(marker in m for marker in no_tool_markers)
    return ModelCapabilities(
        provider=p or "unknown",
        model=model or "unknown",
        tools=tools,
        streaming=True,
        vision=any(marker in m for marker in vision_markers),
        long_context=any(marker in m for marker in long_markers),
        local=local,
        confidence=0.85 if m else 0.35,
    )



class SpecialistCapabilityError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CapabilityDecision:
    allowed: bool
    agent: str
    tool: str
    required_scopes: tuple[str, ...]
    granted_scopes: tuple[str, ...]
    missing_scopes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": CAPABILITY_PROTOCOL,
            "allowed": self.allowed,
            "agent": self.agent,
            "tool": self.tool,
            "requiredScopes": list(self.required_scopes),
            "grantedScopes": list(self.granted_scopes),
            "missingScopes": list(self.missing_scopes),
        }


_SYSTEM_INSPECTION_TOOLS = {
    "system_info",
    "security_audit",
    "binary_inspect",
    "dependency_inventory",
    "workspace_permissions",
    "local_ports",
    "apk_metadata",
}
_CHECKPOINT_TOOLS = {"checkpoint_create", "checkpoint_restore"}


def required_scopes(descriptor: dict[str, Any]) -> tuple[str, ...]:
    name = str(descriptor.get("name") or "")
    risk = str(descriptor.get("risk") or "read_only")
    required: list[str] = []

    if name in {"http_get", "web_search"} or risk == "network":
        required.append("network")
    elif name == "shell" or risk == "system_change":
        required.append("run_shell")
    elif risk in {"workspace_write", "destructive"}:
        required.append("write_workspace")
    else:
        required.append("read_workspace")

    if name in _SYSTEM_INSPECTION_TOOLS:
        required.append("system_inspect")
    if name in _CHECKPOINT_TOOLS:
        required.append("manage_checkpoints")
    if name == "create_zip":
        required.append("package_release")
    if risk == "destructive":
        required.append("destructive")
    if risk == "sensitive":
        required.append("sensitive")
    return tuple(dict.fromkeys(required))


def decide_specialist_capability(
    manifest: AgentManifest,
    descriptor: dict[str, Any],
) -> CapabilityDecision:
    required = required_scopes(descriptor)
    granted = tuple(dict.fromkeys(manifest.permission_scopes))
    missing = tuple(scope for scope in required if scope not in granted)
    return CapabilityDecision(
        allowed=not missing,
        agent=manifest.id,
        tool=str(descriptor.get("name") or ""),
        required_scopes=required,
        granted_scopes=granted,
        missing_scopes=missing,
    )


def enforce_specialist_capability(
    manifest: AgentManifest,
    descriptor: dict[str, Any],
) -> CapabilityDecision:
    decision = decide_specialist_capability(manifest, descriptor)
    if not decision.allowed:
        raise SpecialistCapabilityError(
            f"Specialist {manifest.id} cannot use {decision.tool}; missing scopes: "
            + ", ".join(decision.missing_scopes)
        )
    return decision
