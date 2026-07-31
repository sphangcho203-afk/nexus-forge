from pathlib import Path

from nexus.tui.commands import COMMANDS, command_help
from nexus.tui.errors import classify_error
from nexus.exceptions import AuthenticationError


def test_command_palette_contains_provider_workflow():
    assert "/connect" in COMMANDS
    assert "/models" in COMMANDS
    assert "Ctrl+P" in command_help()


def test_auth_error_is_clean():
    card = classify_error(AuthenticationError("bad key"))
    assert card.title == "Authentication failed"
    assert "replace" in card.action.lower()
