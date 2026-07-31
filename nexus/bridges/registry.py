from __future__ import annotations

from .models import BridgeSpec


BRIDGE_SPECS: tuple[BridgeSpec, ...] = (
    BridgeSpec(
        id="native",
        name="NEXUS Native",
        executables=(),
        description="NEXUS provider-neutral planner, tools, evidence ledger, and verification loop.",
        capabilities=("chat", "tools", "edits", "sessions", "checkpoints", "verification"),
        supports_resume=True,
        official_product="NEXUS",
    ),
    BridgeSpec(
        id="codex",
        name="OpenAI Codex CLI",
        executables=("codex",),
        description="Delegate coding work to the locally installed Codex CLI using its own account and sandbox policy.",
        capabilities=("chat", "tools", "edits", "review", "sessions", "structured-output"),
        status_candidates=(("login", "status"),),
        login_candidates=(("login",), ("--login",)),
        device_login_candidates=(("login", "--device-auth"),),
        logout_candidates=(("logout",),),
        update_candidates=(),
        interactive_args=(),
        structured_output="jsonl",
        supports_resume=True,
        official_product="OpenAI Codex CLI",
    ),
    BridgeSpec(
        id="claude",
        name="Claude Code",
        executables=("claude",),
        description="Delegate to Claude Code while preserving its official permissions, account, and session store.",
        capabilities=("chat", "tools", "edits", "mcp", "sessions", "structured-output"),
        status_candidates=(("auth", "status"),),
        login_candidates=(("auth", "login"),),
        logout_candidates=(("auth", "logout"),),
        update_candidates=(("update",),),
        interactive_args=(),
        structured_output="jsonl",
        supports_resume=True,
        official_product="Claude Code",
    ),
    BridgeSpec(
        id="cursor",
        name="Cursor Agent",
        executables=("cursor-agent",),
        description="Delegate to Cursor Agent CLI with browser login, model selection, and structured stream output.",
        capabilities=("chat", "tools", "edits", "mcp", "sessions", "structured-output"),
        status_candidates=(("status",),),
        login_candidates=(("login",),),
        logout_candidates=(("logout",),),
        update_candidates=(("update",), ("upgrade",)),
        interactive_args=(),
        structured_output="jsonl",
        supports_resume=True,
        official_product="Cursor Agent CLI",
    ),
    BridgeSpec(
        id="hermes",
        name="Hermes Agent",
        executables=("hermes",),
        description="Delegate to Hermes Agent profiles and provider setup without copying its credentials into NEXUS.",
        capabilities=("chat", "tools", "skills", "mcp", "profiles", "sessions"),
        status_candidates=(),
        login_candidates=(("model",), ("auth",)),
        logout_candidates=(),
        update_candidates=(),
        interactive_args=(),
        structured_output="text",
        supports_resume=True,
        official_product="Hermes Agent",
    ),
    BridgeSpec(
        id="codex-security",
        name="Codex Security",
        executables=(),
        description="Official GitHub-connected Codex Security handoff. It is not presented as a local CLI bridge.",
        capabilities=("threat-model", "validation", "remediation", "github-handoff"),
        handoff_only=True,
        official_product="Codex Security",
    ),
)

BRIDGE_INDEX = {spec.id: spec for spec in BRIDGE_SPECS}


def get_bridge_spec(bridge_id: str) -> BridgeSpec:
    key = bridge_id.strip().lower()
    try:
        return BRIDGE_INDEX[key]
    except KeyError as exc:
        raise ValueError(f"Unknown agent bridge: {bridge_id}") from exc
