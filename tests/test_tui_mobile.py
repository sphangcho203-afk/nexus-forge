from pathlib import Path

from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output import DummyOutput

from nexus.tui.application import NexusTUIApplication
from nexus.tui.commands import SlashMenuState, filter_commands


def test_slash_opens_all_commands_and_filters():
    all_commands = filter_commands("/")
    assert len(all_commands) >= 15
    assert any(item.name == "/connect" for item in all_commands)
    assert [item.name for item in filter_commands("/mo")] == ["/model", "/models", "/motion"]
    assert filter_commands("/run fix tests") == []


def test_slash_menu_arrow_selection_wraps():
    state = SlashMenuState()
    state.update("/mo")
    assert state.current is not None
    assert state.current.name == "/model"
    state.move(1)
    assert state.current is not None
    assert state.current.name == "/models"
    state.move(1)
    assert state.current is not None
    assert state.current.name == "/motion"
    state.move(1)
    assert state.current is not None
    assert state.current.name == "/model"


def test_mobile_tui_disables_mouse_reporting_and_keeps_composer_focus(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())
        assert ui.app.mouse_support() is False
        assert ui.app.layout.current_control is ui.composer.control
        ui.composer.buffer.set_document(ui.composer.buffer.document.insert_after("/"), bypass_readonly=True)
        assert ui.slash_menu.visible is True
        assert ui.slash_menu.current is not None
        assert ui.slash_menu.current.name == "/about"


def test_alpha32_home_has_operator_core_and_live_clock(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())
        assert "NEXUS FORGE // MISSION HOME" in ui.conversation.text
        assert "START A MISSION" in ui.conversation.text
        assert "NEXI // OPERATOR CORE" in ui.conversation.text
        clock = ui._clock_text()
        assert len(clock) == 8 and clock.count(":") == 2


def test_alpha32_recovery_surface_is_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(
            tmp_path,
            input=pipe,
            output=DummyOutput(),
            startup_notice="Native surface exited unexpectedly.",
        )
        assert ui.fallback_mode is True
        assert "Native surface exited unexpectedly" in ui.conversation.text
