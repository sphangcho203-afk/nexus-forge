from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class BridgeSpec:
    id: str
    name: str
    executables: tuple[str, ...]
    description: str
    capabilities: tuple[str, ...]
    version_args: tuple[str, ...] = ("--version",)
    status_candidates: tuple[tuple[str, ...], ...] = ()
    login_candidates: tuple[tuple[str, ...], ...] = ()
    device_login_candidates: tuple[tuple[str, ...], ...] = ()
    logout_candidates: tuple[tuple[str, ...], ...] = ()
    update_candidates: tuple[tuple[str, ...], ...] = ()
    interactive_args: tuple[str, ...] = ()
    structured_output: str = "text"
    supports_resume: bool = False
    handoff_only: bool = False
    official_product: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class BridgeState:
    id: str
    name: str
    installed: bool
    executable: str | None
    version: str | None
    auth: str
    detail: str
    active: bool
    capabilities: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    supports_resume: bool = False
    handoff_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class BridgeAction:
    bridge: str
    action: str
    mode: str
    argv: tuple[str, ...] = ()
    cwd: str = ""
    label: str = ""
    detail: str = ""
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["argv"] = list(self.argv)
        return value


@dataclass(slots=True)
class BridgeResult:
    bridge: str
    output: str
    session_id: str | None
    exit_code: int
    duration_ms: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
