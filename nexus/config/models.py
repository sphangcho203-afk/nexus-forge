from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def _require_choice(name: str, value: str, choices: set[str]) -> None:
    if value not in choices:
        expected = ", ".join(sorted(choices))
        raise ValueError(f"{name} must be one of: {expected}")


def _require_range(name: str, value: int, minimum: int, maximum: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")


@dataclass(slots=True)
class UIConfig:
    animations: bool = True
    theme: str = "auto"
    markdown: bool = True

    def __post_init__(self) -> None:
        _require_choice("ui.theme", self.theme, {"auto", "dark", "light", "mono"})


@dataclass(slots=True)
class AgentConfig:
    max_iterations: int = 24
    max_repairs: int = 3
    no_progress_limit: int = 4
    brain_mode: str = "deep"
    permission_mode: str = "balanced"
    timeout_seconds: int = 120

    def __post_init__(self) -> None:
        _require_range("agent.max_iterations", self.max_iterations, 1, 100)
        _require_range("agent.max_repairs", self.max_repairs, 0, 10)
        _require_range("agent.no_progress_limit", self.no_progress_limit, 2, 12)
        _require_choice("agent.brain_mode", self.brain_mode, {"standard", "deep"})
        _require_choice(
            "agent.permission_mode",
            self.permission_mode,
            {"strict", "balanced", "autonomous"},
        )
        _require_range("agent.timeout_seconds", self.timeout_seconds, 5, 3600)


@dataclass(slots=True)
class RoutingConfig:
    mode: str = "balanced"
    default_provider: str = "mock"
    default_model: str = "nexus-mock"
    fallback: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        _require_choice(
            "routing.mode",
            self.mode,
            {"manual", "balanced", "fast", "quality", "cheap", "offline", "fallback"},
        )
        self.fallback = list(self.fallback)


@dataclass(slots=True)
class WorkspaceConfig:
    allowed_paths: list[str] = field(default_factory=lambda: ["."])
    protect_secrets: bool = True

    def __post_init__(self) -> None:
        self.allowed_paths = list(self.allowed_paths)
        if not self.allowed_paths:
            raise ValueError("workspace.allowed_paths must contain at least one path")


@dataclass(slots=True)
class MemoryConfig:
    enabled: bool = True
    persist_sessions: bool = True


@dataclass(slots=True)
class LoggingConfig:
    level: str = "info"
    redact_secrets: bool = True

    def __post_init__(self) -> None:
        _require_choice("logging.level", self.level, {"debug", "info", "warning", "error"})




@dataclass(slots=True)
class BridgeConfig:
    active: str = "native"
    timeout_seconds: int = 1200
    check_versions: bool = True

    def __post_init__(self) -> None:
        _require_choice(
            "bridges.active",
            self.active,
            {"native", "codex", "claude", "cursor", "hermes"},
        )
        _require_range("bridges.timeout_seconds", self.timeout_seconds, 30, 7200)

@dataclass(slots=True)
class ProviderConfig:
    type: str = "openai_compatible"
    display_name: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    default_model: str | None = None
    models_path: str = "/models"
    chat_path: str = "/chat/completions"
    timeout_seconds: int = 60
    headers: dict[str, str] = field(default_factory=dict)
    organization: str | None = None
    project: str | None = None
    verify_ssl: bool = True
    auth_header: str = "Authorization"
    auth_prefix: str = "Bearer "
    enabled: bool = True
    quarantined: bool = False
    quarantine_reason: str | None = None

    def __post_init__(self) -> None:
        _require_choice(
            "provider.type",
            self.type,
            {"openai_compatible", "anthropic", "gemini", "local"},
        )
        _require_range("provider.timeout_seconds", self.timeout_seconds, 5, 600)
        self.headers = {str(k).strip(): str(v).strip() for k, v in dict(self.headers).items()}
        for name, value in self.headers.items():
            if not name or any(ch in name for ch in "\r\n:"):
                raise ValueError("provider header names must be single-line HTTP header names")
            if any(ch in value for ch in "\r\n"):
                raise ValueError("provider header values must be single-line")
            if name.lower() in {"authorization", "proxy-authorization", "x-api-key", "api-key"}:
                raise ValueError("provider secrets must use the credential store, not headers")
        for field_name in ("models_path", "chat_path"):
            value = getattr(self, field_name)
            if not value.startswith("/") or any(ch.isspace() for ch in value):
                raise ValueError(f"provider.{field_name} must be an absolute URL path")
        if not self.auth_header or any(ch in self.auth_header for ch in "\r\n:"):
            raise ValueError("provider.auth_header must be a valid HTTP header name")
        if any(ch in self.auth_prefix for ch in "\r\n"):
            raise ValueError("provider.auth_prefix must be single-line")
        if self.display_name is not None:
            self.display_name = self.display_name.strip() or None
        if self.organization is not None:
            self.organization = self.organization.strip() or None
        if self.project is not None:
            self.project = self.project.strip() or None
        if self.quarantine_reason is not None:
            self.quarantine_reason = self.quarantine_reason.strip() or None
        if self.quarantined:
            self.enabled = False


@dataclass(slots=True)
class NexusConfig:
    ui: UIConfig = field(default_factory=UIConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    routing: RoutingConfig = field(default_factory=RoutingConfig)
    workspace: WorkspaceConfig = field(default_factory=WorkspaceConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    bridges: BridgeConfig = field(default_factory=BridgeConfig)
    providers: dict[str, ProviderConfig] = field(default_factory=dict)

    @classmethod
    def model_validate(cls, raw: dict[str, Any] | None) -> "NexusConfig":
        raw = dict(raw or {})

        def section(name: str) -> dict[str, Any]:
            value = raw.get(name, {})
            if value is None:
                return {}
            if not isinstance(value, dict):
                raise ValueError(f"{name} must be a mapping")
            return dict(value)

        providers_raw = section("providers")
        providers: dict[str, ProviderConfig] = {}
        for name, value in providers_raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"providers.{name} must be a mapping")
            providers[str(name)] = ProviderConfig(**value)

        return cls(
            ui=UIConfig(**section("ui")),
            agent=AgentConfig(**section("agent")),
            routing=RoutingConfig(**section("routing")),
            workspace=WorkspaceConfig(**section("workspace")),
            memory=MemoryConfig(**section("memory")),
            logging=LoggingConfig(**section("logging")),
            bridges=BridgeConfig(**section("bridges")),
            providers=providers,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        del mode
        return asdict(self)
