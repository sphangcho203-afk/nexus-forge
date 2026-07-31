from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, slots=True)
class CommandSpec:
    name: str
    description: str
    takes_argument: bool = False
    argument_hint: str = ""
    aliases: tuple[str, ...] = ()
    category: str = "system"

    @property
    def display(self) -> str:
        return f"{self.name} {self.argument_hint}".rstrip()


_COMMAND_SPECS: tuple[CommandSpec, ...] = (
    # Provider and model control
    CommandSpec("/connect", "Open NEXUS Provider Control", category="providers"),
    CommandSpec("/credentials", "Open NEXUS Provider Control for credentials and routes", aliases=("/edit-provider", "/provider-settings"), category="providers"),
    CommandSpec("/providers", "Open NEXUS Provider Control", category="providers"),
    CommandSpec("/models", "Search and select a live model", category="providers"),
    CommandSpec("/provider", "Choose an account, local model, API, or offline engine", True, "PROVIDER", category="providers"),
    CommandSpec("/connections", "Manage official accounts, MCP tools, and service APIs", category="providers"),
    CommandSpec("/model", "Open the live model selector", True, "MODEL", category="providers"),
    CommandSpec("/provider-test", "Test endpoint, authentication, and live models", True, "PROVIDER", category="providers"),
    CommandSpec("/provider-add", "Create a named compatible provider profile", True, "NAME", category="providers"),
    CommandSpec("/provider-remove", "Delete a custom provider profile", True, "NAME", category="providers"),
    # External agent bridge
    CommandSpec("/hub", "Open the preferred-agent hub", aliases=("/agent-hub",), category="bridges"),
    CommandSpec("/agent-use", "Select NEXUS, Codex, Claude Code, Cursor, or Hermes", True, "AGENT", category="bridges"),
    CommandSpec("/agent-login", "Run the selected agent's official sign-in flow", True, "AGENT", category="bridges"),
    CommandSpec("/agent-status", "Refresh installation, version, and sign-in status", True, "AGENT", category="bridges"),
    CommandSpec("/agent-open", "Open an installed agent's native terminal interface", True, "AGENT", category="bridges"),
    CommandSpec("/agent-update", "Run an installed agent's official updater", True, "AGENT", category="bridges"),
    CommandSpec("/agent-logout", "Run an installed agent's official logout flow", True, "AGENT", category="bridges"),
    CommandSpec("/codex-security", "Open the official Codex Security handoff", category="bridges"),
    # Agent work modes
    CommandSpec("/run", "Run the controlled engineering agent", True, "TASK", category="agent"),
    CommandSpec("/plan", "Create a structured execution plan", True, "TASK", category="agent"),
    CommandSpec("/review", "Review code without modifying files", True, "TASK", category="agent"),
    CommandSpec("/debug", "Investigate a failure and propose a verified fix", True, "TASK", category="agent"),
    CommandSpec("/security", "Run an authorised defensive security audit", True, "SCOPE", category="agent"),
    CommandSpec("/docs", "Improve technical documentation", True, "TASK", category="agent"),
    CommandSpec(
        "/btw",
        "Ask a quick context-aware question without interrupting or saving it",
        True,
        "QUESTION",
        aliases=("/side",),
        category="agent",
    ),
    CommandSpec("/cancel", "Cancel the active task", aliases=("/stop",), category="agent"),
    # Workspace and evidence
    CommandSpec("/map", "Build and display a repository map", category="workspace"),
    CommandSpec("/index", "Refresh repository context", category="workspace"),
    CommandSpec("/git", "Show Git status", category="workspace"),
    CommandSpec("/diff", "Show the current Git diff", category="workspace"),
    CommandSpec("/test", "Run the repository test workflow through the agent", True, "TARGET", category="workspace"),
    CommandSpec("/read", "Read a UTF-8 workspace file", True, "FILE", category="workspace"),
    CommandSpec("/search", "Search workspace text with ripgrep", True, "QUERY", category="workspace"),
    CommandSpec("/shell", "Run an approved local workspace command", True, "COMMAND", category="workspace"),
    CommandSpec("/audit", "Run the local defensive source and secret audit", category="workspace"),
    CommandSpec("/hash", "Calculate SHA-256 for a workspace file", True, "FILE", category="workspace"),
    CommandSpec("/inspect", "Inspect metadata for an authorised local binary", True, "FILE", category="workspace"),
    CommandSpec("/deps", "Inventory local dependency manifests", category="workspace"),
    CommandSpec("/perm-audit", "Audit workspace file permissions", category="workspace"),
    CommandSpec("/ports", "List local listening sockets without external scanning", category="workspace"),
    CommandSpec("/apk", "Inspect metadata for an authorised local APK", True, "FILE", category="workspace"),
    CommandSpec("/tools", "Inspect tools, schemas, and risk levels", category="workspace"),
    CommandSpec("/agents", "Inspect specialist agents", category="workspace"),
    CommandSpec("/brain", "Inspect the cognitive core, loop, gates, and recovery policy", category="workspace"),
    CommandSpec("/fabric", "Inspect mission budgets, agent teams, provider circuits, and skill contracts", category="mission"),
    CommandSpec("/memory", "Inspect persistent memory records", category="workspace"),
    CommandSpec("/mission", "Open the canonical mission control summary", category="mission"),
    CommandSpec("/evidence", "Inspect evidence and verification records for the active mission", category="mission"),
    CommandSpec("/changes", "Inspect workspace-changing tool activity for the active mission", category="mission"),
    CommandSpec("/team", "Inspect specialist assignments and workflow ownership", category="mission"),
    CommandSpec("/world", "Inspect observed facts, unknowns, constraints, and risks", category="mission"),
    CommandSpec("/skills", "Inspect installed NEXUS skills", category="skills"),
    CommandSpec("/skill", "Run an installed skill through the permission system", True, "SKILL", category="skills"),
    # Session and diagnostics
    CommandSpec("/sessions", "Browse recent sessions", category="session"),
    CommandSpec("/resume", "Resume a saved session", category="session"),
    CommandSpec("/fork", "Fork a saved session into a new branch", category="session"),
    CommandSpec("/checkpoints", "List rollback checkpoints", category="session"),
    CommandSpec("/checkpoint", "Create a checkpoint for selected files", True, "FILES", category="session"),
    CommandSpec("/undo", "Restore a rollback checkpoint", True, "CHECKPOINT", category="session"),
    CommandSpec("/new", "Start a fresh conversation", aliases=("/clear-session",), category="session"),
    CommandSpec("/compact", "Compact the visible thread while preserving the saved session", category="session"),
    CommandSpec("/clear", "Clear the visible conversation", category="session"),
    CommandSpec("/setup", "Open the guided NEXUS first-run and system setup", category="system"),
    CommandSpec("/status", "Show runtime, provider, workspace, and task status", category="system"),
    CommandSpec("/doctor", "Show runtime diagnostics", category="system"),
    CommandSpec("/health", "Run the full local reliability check", category="system"),
    CommandSpec("/repair", "Repair safe local state and quarantine damaged sessions", category="system"),
    CommandSpec("/support", "Create a privacy-preserving support bundle", category="system"),
    CommandSpec("/activity", "Show recent structured activity events", category="system"),
    CommandSpec("/workspace", "Show workspace classification and file telemetry", category="system"),
    CommandSpec("/route", "Show provider route and fallback state", category="providers"),
    CommandSpec("/usage", "Show local session activity and elapsed time", category="system"),
    CommandSpec("/recovery", "Show recovery options for the last failed request", category="system"),
    CommandSpec("/retry", "Retry the last submitted task", category="agent"),
    CommandSpec("/permissions", "Choose strict, balanced, or autonomous mode", category="system"),
    CommandSpec("/theme", "Select a restrained visual theme", category="interface"),
    CommandSpec("/motion", "Choose full, reduced, or disabled motion", category="interface"),
    CommandSpec("/about", "Show NEXUS architecture and safety boundaries", category="interface"),
    CommandSpec("/terms", "Review NEXUS terms, privacy, and safe-use boundaries", category="interface"),
    CommandSpec("/font", "Show the optional, reversible Termux font controls", category="interface"),
    CommandSpec("/keymap", "Show the universal keyboard control map", category="interface"),
    CommandSpec("/layout", "Choose system, expanded, or compact layout", category="interface"),
    CommandSpec("/details", "Toggle expanded activity details", category="interface"),
    CommandSpec("/boot", "Replay the FORGE startup sequence", category="interface"),
    CommandSpec("/help", "Show commands and keyboard controls", aliases=("/commands",), category="interface"),
    CommandSpec("/exit", "Close NEXUS cleanly", aliases=("/quit", "/q"), category="interface"),
)

# The user-facing command deck is intentionally global A→Z. Categories remain
# metadata for filtering and display, never an excuse for an arbitrary menu.
COMMAND_SPECS: tuple[CommandSpec, ...] = tuple(sorted(_COMMAND_SPECS, key=lambda spec: spec.name))

COMMANDS: dict[str, str] = {spec.name: spec.description for spec in COMMAND_SPECS}
COMMAND_INDEX: dict[str, CommandSpec] = {
    alias: spec
    for spec in COMMAND_SPECS
    for alias in (spec.name, *spec.aliases)
}


def filter_commands(text: str) -> list[CommandSpec]:
    """Return slash commands matching the command token currently being typed."""
    if not text.startswith("/"):
        return []
    token = text.split(maxsplit=1)[0].lower()
    if " " in text and token in COMMAND_INDEX:
        return []
    query = token.lstrip("/")
    name_matches = [
        spec
        for spec in COMMAND_SPECS
        if spec.name.startswith(token)
        or any(alias.startswith(token) for alias in spec.aliases)
    ]
    if name_matches:
        return name_matches
    return [
        spec
        for spec in COMMAND_SPECS
        if query in spec.description.lower() or query in spec.category.lower()
    ]


def resolve_command(name: str) -> CommandSpec | None:
    return COMMAND_INDEX.get(name.lower())


def command_help(specs: Iterable[CommandSpec] = COMMAND_SPECS) -> str:
    lines = ["NEXUS COMMAND SYSTEM · A→Z", ""]
    for spec in sorted(specs, key=lambda item: item.name):
        lines.append(f"{spec.display:<25} [{spec.category.upper():10}] {spec.description}")
    lines.extend([
        "",
        "Keyboard",
        "/       open command deck",
        "Ctrl+P  open command palette",
        "↑ / ↓   select",
        "← / Esc go back",
        "→ / Enter confirm",
        "PgUp/Dn scroll",
        "Ctrl+C  cancel active task; press again to exit",
    ])
    return "\n".join(lines)


class SlashMenuState:
    """Small, testable state machine for the mobile slash-command menu."""

    def __init__(self) -> None:
        self.query = ""
        self.matches: list[CommandSpec] = []
        self.selected = 0

    @property
    def visible(self) -> bool:
        return bool(self.matches)

    @property
    def current(self) -> CommandSpec | None:
        if not self.matches:
            return None
        self.selected = min(self.selected, len(self.matches) - 1)
        return self.matches[self.selected]

    def update(self, text: str) -> None:
        previous_name = self.current.name if self.current else None
        self.query = text
        self.matches = filter_commands(text)
        if not self.matches:
            self.selected = 0
            return
        if previous_name:
            for index, spec in enumerate(self.matches):
                if spec.name == previous_name:
                    self.selected = index
                    break
            else:
                self.selected = 0
        else:
            self.selected = 0

    def move(self, delta: int) -> None:
        if not self.matches:
            return
        self.selected = (self.selected + delta) % len(self.matches)

    def close(self) -> None:
        self.query = ""
        self.matches = []
        self.selected = 0
