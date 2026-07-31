from __future__ import annotations

import json
from pathlib import Path

from nexus.setup import (
    CURRENT_AGREEMENT_VERSION,
    accept_agreement,
    complete_setup,
    load_setup_state,
    run_setup,
    setup_complete,
    setup_payload,
)


def test_headless_setup_uses_confirmation_not_magic_accept_word(tmp_path: Path) -> None:
    state_path = tmp_path / "setup.json"
    prompts: list[str] = []
    accepted = run_setup(
        state_path=state_path,
        input_fn=lambda prompt: prompts.append(prompt) or "yes",
        source="test",
        output=lambda _line: None,
    )
    assert accepted is True
    assert setup_complete(state_path) is True
    assert prompts == ["Continue with these boundaries? [y/N]: "]


def test_native_setup_can_accept_then_complete_in_separate_steps(tmp_path: Path) -> None:
    state_path = tmp_path / "setup.json"
    state = accept_agreement(state_path=state_path, source="native-interface", completed=False)
    assert state.completed is False
    assert setup_complete(state_path) is False
    payload = setup_payload(state_path)
    assert payload["agreementAccepted"] is True
    assert payload["current"] is False
    completed = complete_setup(state_path=state_path, source="native-interface")
    assert completed.completed is True
    assert setup_complete(state_path) is True


def test_setup_does_not_write_acceptance_when_operator_declines(tmp_path: Path) -> None:
    state_path = tmp_path / "setup.json"
    accepted = run_setup(
        state_path=state_path,
        input_fn=lambda _prompt: "no",
        output=lambda _line: None,
    )
    assert accepted is False
    assert setup_complete(state_path) is False
    assert not state_path.exists()


def test_accept_agreement_uses_private_atomic_state(tmp_path: Path) -> None:
    state_path = tmp_path / "nested" / "setup.json"
    state = accept_agreement(state_path=state_path, source="test")
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["agreementVersion"] == CURRENT_AGREEMENT_VERSION
    assert payload["completed"] is True
    assert state.source == "test"
    assert state_path.stat().st_mode & 0o777 == 0o600
