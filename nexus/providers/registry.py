from __future__ import annotations

from dataclasses import replace
import os

from nexus.auth.store import CredentialStore
from nexus.config.models import NexusConfig, ProviderConfig
from nexus.providers.base import BaseProvider
from nexus.providers.mock import MockProvider
from nexus.providers.openai_compatible import OpenAICompatibleProvider
from nexus.providers.anthropic import AnthropicProvider
from nexus.providers.gemini import GeminiProvider
from nexus.exceptions import ConfigurationError

# OpenAI-compatible built-ins. Keep this public shape for older integrations and
# tests while ProviderRegistry.profile() exposes the richer alpha.18 settings.
BUILTINS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "together": ("https://api.together.xyz/v1", "TOGETHER_API_KEY"),
    "mistral": ("https://api.mistral.ai/v1", "MISTRAL_API_KEY"),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    "fireworks": ("https://api.fireworks.ai/inference/v1", "FIREWORKS_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
    "ollama": ("http://127.0.0.1:11434/v1", None),
    "lmstudio": ("http://127.0.0.1:1234/v1", None),
}

SPECIAL_BUILTINS: dict[str, ProviderConfig] = {
    "anthropic": ProviderConfig(
        type="anthropic",
        display_name="Anthropic",
        base_url="https://api.anthropic.com/v1",
        api_key_env="ANTHROPIC_API_KEY",
        models_path="/models",
        chat_path="/messages",
    ),
    "gemini": ProviderConfig(
        type="gemini",
        display_name="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        api_key_env="GEMINI_API_KEY",
        models_path="/models",
        chat_path="/models/{model}:streamGenerateContent",
    ),
    "mock": ProviderConfig(
        type="local",
        display_name="NEXUS Mock",
        base_url=None,
        api_key_env=None,
        default_model="nexus-mock",
    ),
}

DEFAULT_PROVIDER_MODELS = {
    "mock": "nexus-mock",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-sonnet-4-5",
    "openrouter": "openrouter/auto",
    "openai": "gpt-5-mini",
    "ollama": "llama3.2",
    "lmstudio": "local-model",
}

DISPLAY_NAMES = {
    "openai": "OpenAI",
    "groq": "Groq",
    "openrouter": "OpenRouter",
    "together": "Together AI",
    "mistral": "Mistral",
    "deepseek": "DeepSeek",
    "fireworks": "Fireworks AI",
    "xai": "xAI",
    "ollama": "Ollama",
    "lmstudio": "LM Studio",
}


class ProviderRegistry:
    def __init__(self, config: NexusConfig, credentials: CredentialStore | None = None) -> None:
        self.config = config
        self.credentials = credentials or CredentialStore()

    def names(self) -> list[str]:
        return sorted({*SPECIAL_BUILTINS, *BUILTINS, *self.config.providers})

    def is_builtin(self, name: str) -> bool:
        return name in SPECIAL_BUILTINS or name in BUILTINS

    def is_custom(self, name: str) -> bool:
        return name in self.config.providers and not self.is_builtin(name)

    def profile(self, name: str) -> ProviderConfig:
        configured = self.config.providers.get(name)
        if configured is not None:
            # Return a detached value so callers cannot mutate config without an
            # explicit save operation.
            return replace(configured, headers=dict(configured.headers))
        if name in SPECIAL_BUILTINS:
            profile = SPECIAL_BUILTINS[name]
            return replace(profile, headers=dict(profile.headers))
        if name in BUILTINS:
            base, env_name = BUILTINS[name]
            provider_type = "local" if env_name is None else "openai_compatible"
            return ProviderConfig(
                type=provider_type,
                display_name=DISPLAY_NAMES.get(name, name),
                base_url=base,
                api_key_env=env_name,
                default_model=DEFAULT_PROVIDER_MODELS.get(name),
            )
        raise ConfigurationError(f"Unknown provider: {name}")

    def display_name(self, name: str) -> str:
        profile = self.profile(name)
        return profile.display_name or DISPLAY_NAMES.get(name, name.replace("-", " ").title())

    def env_name(self, name: str) -> str | None:
        return self.profile(name).api_key_env

    def credential(self, name: str) -> str | None:
        env_name = self.env_name(name)
        return self.credentials.get(name) or (os.getenv(env_name) if env_name else None)

    def connected(self, name: str) -> bool:
        profile = self.profile(name)
        if not profile.enabled or profile.quarantined:
            return False
        return profile.api_key_env is None or bool(self.credential(name))

    def base_url(self, name: str) -> str | None:
        return self.profile(name).base_url

    def endpoint_editable(self, name: str) -> bool:
        return name != "mock"

    def default_model(self, name: str) -> str:
        profile = self.profile(name)
        if profile.default_model:
            return profile.default_model
        if self.config.routing.default_provider == name and self.config.routing.default_model:
            return self.config.routing.default_model
        return DEFAULT_PROVIDER_MODELS.get(name, "configured-model")

    def request_headers(self, name: str) -> dict[str, str]:
        profile = self.profile(name)
        headers = dict(profile.headers)
        if profile.organization and name == "openai":
            headers.setdefault("OpenAI-Organization", profile.organization)
        if profile.project and name == "openai":
            headers.setdefault("OpenAI-Project", profile.project)
        return headers

    def create(self, name: str, model: str | None = None) -> BaseProvider:
        profile = self.profile(name)
        if profile.quarantined:
            reason = profile.quarantine_reason or "connection test failed"
            raise ConfigurationError(f"Provider {name} is quarantined: {reason}")
        if not profile.enabled:
            raise ConfigurationError(f"Provider {name} is disabled")
        selected_model = model or self.default_model(name)
        key = self.credential(name)
        headers = self.request_headers(name)
        if name == "mock" or profile.type == "local" and profile.base_url is None:
            return MockProvider(selected_model)
        if profile.type == "anthropic":
            return AnthropicProvider(
                selected_model,
                name=name,
                api_key_env=profile.api_key_env or "ANTHROPIC_API_KEY",
                timeout_seconds=profile.timeout_seconds,
                api_key=key,
                base_url=profile.base_url or "https://api.anthropic.com/v1",
                messages_path=profile.chat_path,
                headers=headers,
                verify_ssl=profile.verify_ssl,
            )
        if profile.type == "gemini":
            return GeminiProvider(
                selected_model,
                name=name,
                api_key_env=profile.api_key_env or "GEMINI_API_KEY",
                timeout_seconds=profile.timeout_seconds,
                api_key=key,
                base_url=profile.base_url or "https://generativelanguage.googleapis.com/v1beta",
                headers=headers,
                verify_ssl=profile.verify_ssl,
            )
        if not profile.base_url:
            raise ConfigurationError(f"Provider {name} requires a base URL")
        return OpenAICompatibleProvider(
            name,
            selected_model,
            profile.base_url,
            profile.api_key_env,
            profile.timeout_seconds,
            api_key=key,
            chat_path=profile.chat_path,
            headers=headers,
            verify_ssl=profile.verify_ssl,
            auth_header=profile.auth_header,
            auth_prefix=profile.auth_prefix,
        )
