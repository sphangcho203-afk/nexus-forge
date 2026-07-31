import asyncio
from pathlib import Path

import pytest
from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output import DummyOutput

from nexus.tui.application import NexusTUIApplication


@pytest.mark.asyncio
async def test_tui_starts_and_exits(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())
        task = asyncio.create_task(ui.run_async())
        await asyncio.sleep(0.05)
        pipe.send_bytes(b"\x03")
        await asyncio.wait_for(task, timeout=2)
