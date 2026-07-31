from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from nexus.constants import DEFAULT_SETUP_PATH


CURRENT_AGREEMENT_VERSION = "2026-07"


@dataclass(slots=True)
class SetupState:
    agreement_version: str = ""
    accepted_at: str = ""
    source: str = ""
    completed: bool = False
    completed_at: str = ""

    def to_dict(self) -> dict[str, object]:
        value = asdict(self)
        return {
            "agreementVersion": value["agreement_version"],
            "acceptedAt": value["accepted_at"],
            "source": value["source"],
            "completed": value["completed"],
            "completedAt": value["completed_at"],
        }


def load_setup_state(state_path: Path = DEFAULT_SETUP_PATH) -> SetupState:
    try:
        value = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return SetupState()
    if not isinstance(value, dict):
        return SetupState()
    return SetupState(
        agreement_version=str(value.get("agreementVersion") or ""),
        accepted_at=str(value.get("acceptedAt") or ""),
        source=str(value.get("source") or ""),
        completed=bool(value.get("completed")),
        completed_at=str(value.get("completedAt") or ""),
    )


def _write_setup_state(state: SetupState, state_path: Path) -> SetupState:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_path.with_suffix(state_path.suffix + ".tmp")
    temporary.write_text(json.dumps(state.to_dict(), indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, state_path)
    try:
        os.chmod(state_path, 0o600)
    except OSError:
        pass
    return state


def agreement_accepted(state_path: Path = DEFAULT_SETUP_PATH) -> bool:
    state = load_setup_state(state_path)
    return state.agreement_version == CURRENT_AGREEMENT_VERSION and bool(state.accepted_at)


def setup_complete(state_path: Path = DEFAULT_SETUP_PATH) -> bool:
    state = load_setup_state(state_path)
    return state.completed and state.agreement_version == CURRENT_AGREEMENT_VERSION


def accept_agreement(
    *,
    state_path: Path = DEFAULT_SETUP_PATH,
    source: str = "interactive",
    completed: bool = True,
) -> SetupState:
    now = datetime.now(timezone.utc).isoformat()
    state = SetupState(
        agreement_version=CURRENT_AGREEMENT_VERSION,
        accepted_at=now,
        source=source.strip() or "interactive",
        completed=completed,
        completed_at=now if completed else "",
    )
    return _write_setup_state(state, state_path)


def complete_setup(
    *,
    state_path: Path = DEFAULT_SETUP_PATH,
    source: str = "interface",
) -> SetupState:
    state = load_setup_state(state_path)
    if state.agreement_version != CURRENT_AGREEMENT_VERSION or not state.accepted_at:
        raise ValueError("The current operator agreement must be accepted before setup can complete.")
    state.completed = True
    state.completed_at = datetime.now(timezone.utc).isoformat()
    if not state.source:
        state.source = source.strip() or "interface"
    return _write_setup_state(state, state_path)


def agreement_lines() -> tuple[str, ...]:
    return (
        "Use NEXUS only with repositories, systems, and accounts you are authorised to access.",
        "Official account sign-in stays with that provider; NEXUS does not copy browser tokens.",
        "NEXUS can make mistakes. Review important commands, diffs, and generated changes.",
        "Sensitive operations require approval; remembered grants stay repository and tool scoped.",
    )


def setup_payload(state_path: Path = DEFAULT_SETUP_PATH) -> dict[str, object]:
    state = load_setup_state(state_path)
    return state.to_dict() | {
        "agreementAccepted": agreement_accepted(state_path),
        "current": setup_complete(state_path),
        "agreementVersionCurrent": CURRENT_AGREEMENT_VERSION,
        "agreementLines": list(agreement_lines()),
    }


def run_setup(
    *,
    state_path: Path = DEFAULT_SETUP_PATH,
    accept_terms: bool = False,
    source: str = "cli",
    input_fn: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
) -> bool:
    """Headless fallback. Normal first-run setup lives in the native NEXUS interface."""
    output("")
    output("◆ NEXUS // HEADLESS SETUP")
    for line in agreement_lines():
        output(f"  • {line}")
    if not accept_terms:
        try:
            answer = input_fn("Continue with these boundaries? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            output("\nSetup cancelled. No agreement was saved.")
            return False
        if answer not in {"y", "yes"}:
            output("Setup cancelled. No agreement was saved.")
            return False
    accept_agreement(state_path=state_path, source=source, completed=True)
    output("NEXUS setup complete. The full-screen interface provides guided setup on supported platforms.")
    return True
