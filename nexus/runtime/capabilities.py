from __future__ import annotations

from dataclasses import asdict, dataclass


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

    def to_dict(self) -> dict:
        return asdict(self)


def detect_model_capabilities(provider: str, model: str) -> ModelCapabilities:
    p = provider.lower().strip()
    m = model.lower().strip()
    local = p in {"ollama", "lmstudio", "lm-studio"}
    vision_markers = ("vision", "gpt-4o", "gemini", "claude-3", "claude-sonnet", "pixtral", "llava")
    long_markers = ("gemini", "claude", "gpt-4.1", "gpt-5", "qwen", "deepseek", "mistral-large")
    no_tool_markers = ("embedding", "whisper", "tts", "image", "rerank")
    tools = not any(marker in m for marker in no_tool_markers)
    return ModelCapabilities(
        provider=p or "unknown", model=model or "unknown", tools=tools,
        streaming=True, vision=any(marker in m for marker in vision_markers),
        long_context=any(marker in m for marker in long_markers), local=local,
        confidence=0.85 if m else 0.35,
    )
