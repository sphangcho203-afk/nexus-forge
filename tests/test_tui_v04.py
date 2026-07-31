from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output import DummyOutput

from nexus.tui.application import NexusTUIApplication
from nexus.tui.deck import DeckItem, DeckState


def _ui(tmp_path: Path, monkeypatch, pipe):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())


def test_composer_wraps_vertically_but_enter_is_owned_by_nexus(tmp_path: Path, monkeypatch):
    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        assert ui.composer.buffer.multiline() is True
        assert ui.composer.window.wrap_lines() is True
        assert ui.composer.window.height.min >= 2
        assert ui.composer.window.height.preferred >= 3
        assert ui._composer_submit_enabled() is True


def test_submission_echoes_before_background_work_starts(tmp_path: Path, monkeypatch):
    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        captured = []

        def fake_spawn(awaitable):
            captured.append(awaitable)

        ui.spawn = fake_spawn  # type: ignore[method-assign]
        message = "Design a robust provider system " * 12
        ui.composer.buffer.set_document(Document(message, len(message)), bypass_readonly=True)
        ui._accept_input(ui.composer.buffer)

        assert ui.composer.text == ""
        assert ui.timeline[-1].role == "user"
        assert ui.timeline[-1].status == "SENT"
        assert ui.timeline[-1].text == message.strip()
        assert ui.state.busy is True
        assert ui.state.phase == "QUEUED"
        assert "Design a robust provider system" in ui.conversation.text
        assert captured
        captured[0].close()


def test_deck_state_has_one_navigation_contract():
    chosen = []
    deck = DeckState(
        title="MODELS",
        items=[
            DeckItem("a", "Alpha", "first"),
            DeckItem("b", "Beta", "second"),
            DeckItem("c", "Gamma", "third"),
        ],
        on_select=lambda item: chosen.append(item.value),
        searchable=True,
    )
    assert deck.current and deck.current.value == "a"
    deck.move(1)
    assert deck.current and deck.current.value == "b"
    deck.move(-1)
    assert deck.current and deck.current.value == "a"
    deck.type_text("ga")
    assert [item.value for item in deck.filtered] == ["c"]
    assert deck.current and deck.current.value == "c"
    assert deck.backspace() is True
    assert deck.query == "g"
    deck.set_query("")
    assert deck.backspace() is False


def test_provider_and_permission_lists_use_decks(tmp_path: Path, monkeypatch):
    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        ui.show_provider_deck(connect=False)
        assert ui.deck is not None
        assert ui.deck.title == "PROVIDERS"
        assert ui.deck.current is not None
        assert ui._modal is not None

        ui.close_modal()
        ui.show_permissions_deck()
        assert ui.deck is not None
        assert [item.value for item in ui.deck.items] == ["strict", "balanced", "autonomous"]


@pytest.mark.asyncio
async def test_termux_arrow_sequences_drive_permissions_deck(tmp_path: Path, monkeypatch):
    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        task = asyncio.create_task(ui.run_async())
        await asyncio.sleep(0.05)

        pipe.send_text("/permissions\r")
        await asyncio.sleep(0.12)
        assert ui.deck is not None
        assert ui.deck.title == "PERMISSION MODE"
        assert ui.deck.current is not None
        assert ui.deck.current.value == "strict"

        pipe.send_bytes(b"\x1b[B")  # Termux down arrow.
        await asyncio.sleep(0.05)
        assert ui.deck.current is not None
        assert ui.deck.current.value == "balanced"

        pipe.send_bytes(b"\x1b[C")  # Termux right arrow confirms.
        await asyncio.sleep(0.08)
        assert ui.deck is None
        assert ui.state.mode == "balanced"

        pipe.send_bytes(b"\x03")
        await asyncio.wait_for(task, timeout=2)

@pytest.mark.asyncio
async def test_mock_chat_has_visible_submission_and_completion_states(tmp_path: Path, monkeypatch):
    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        task = asyncio.create_task(ui.run_async())
        await asyncio.sleep(0.05)

        pipe.send_text("Confirm the interface is alive.\r")
        await asyncio.sleep(0.25)

        user_entries = [entry for entry in ui.timeline if entry.role == "user"]
        assistant_entries = [entry for entry in ui.timeline if entry.role == "assistant"]
        assert user_entries and user_entries[-1].status == "SENT"
        assert assistant_entries and assistant_entries[-1].status == "DONE"
        assert ui.state.phase == "READY"
        assert ui.state.busy is False

        pipe.send_bytes(b"\x03")
        await asyncio.wait_for(task, timeout=2)


@pytest.mark.asyncio
async def test_model_selector_is_searchable_and_keyboard_driven(tmp_path: Path, monkeypatch):
    from nexus.providers.catalogue import ModelInfo

    with create_pipe_input() as pipe:
        ui = _ui(tmp_path, monkeypatch, pipe)
        models = [
            ModelInfo(id="gemini-alpha", name="Gemini Alpha", provider="gemini", context_length=1000),
            ModelInfo(id="gemini-beta", name="Gemini Beta", provider="gemini", context_length=2000),
        ]
        await ui.show_model_dialog(prefetched=models)
        assert ui.deck is not None
        assert ui.deck.title.startswith("MODELS")
        assert ui.deck.searchable is True
        ui.deck.type_text("beta")
        assert ui.deck.current is not None
        assert ui.deck.current.value == "gemini-beta"
