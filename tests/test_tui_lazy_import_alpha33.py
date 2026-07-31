from __future__ import annotations

import builtins
import importlib
import sys


def test_command_metadata_does_not_require_prompt_toolkit(monkeypatch):
    for name in list(sys.modules):
        if name == "nexus.tui" or name.startswith("nexus.tui."):
            sys.modules.pop(name, None)

    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "prompt_toolkit" or name.startswith("prompt_toolkit."):
            raise ModuleNotFoundError("prompt_toolkit intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    commands = importlib.import_module("nexus.tui.commands")
    assert commands.COMMAND_SPECS
    assert any(spec.name == "/run" for spec in commands.COMMAND_SPECS)
