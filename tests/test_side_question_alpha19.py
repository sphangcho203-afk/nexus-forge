from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output import DummyOutput

from nexus.component_integrity import client_initialize_params
from nexus.tui.application import NexusTUIApplication
from nexus.tui.commands import resolve_command


def _start_core(tmp_path: Path) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    env["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    return subprocess.Popen(
        [sys.executable, "-m", "nexus.core_rpc", "--workspace", str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        bufsize=1,
    )


def _send(proc: subprocess.Popen[str], request_id: int, method: str, params: dict) -> None:
    assert proc.stdin is not None
    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params,
            }
        )
        + "\n"
    )
    proc.stdin.flush()


def _read_until(proc: subprocess.Popen[str], predicate, timeout: float = 8.0) -> dict:
    assert proc.stdout is not None
    deadline = time.monotonic() + timeout
    seen: list[dict] = []
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                stderr = proc.stderr.read() if proc.stderr else ""
                raise AssertionError(f"core stopped early: {stderr}")
            continue
        payload = json.loads(line)
        seen.append(payload)
        if predicate(payload):
            return payload
    raise AssertionError(f"timed out; messages={seen}")


def test_btw_is_a_discoverable_argument_command() -> None:
    command = resolve_command("/btw")
    assert command is not None
    assert command.takes_argument is True
    assert command.argument_hint == "QUESTION"


def test_fallback_accepts_btw_while_main_work_is_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())
        ui.state.busy = True
        captured = []
        ui.spawn = captured.append  # type: ignore[method-assign]
        text = "/btw what is happening?"
        ui.composer.buffer.set_document(
            Document(text, len(text)), bypass_readonly=True
        )

        ui._accept_input(ui.composer.buffer)

        assert ui.composer.text == ""
        assert ui.state.busy is True
        assert len(captured) == 1
        captured[0].close()


@pytest.mark.asyncio
async def test_fallback_side_question_is_ephemeral(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    with create_pipe_input() as pipe:
        ui = NexusTUIApplication(tmp_path, input=pipe, output=DummyOutput())
        ui.state.busy = True
        history_before = list(ui.history)

        await ui.ask_side_question("What is this panel?")

        assert ui.state.busy is True
        assert ui.history == history_before
        assert ui._last_side_question == "What is this panel?"
        assert "What is this panel?" in ui._last_side_answer
        assert ui._modal is not None


def test_side_question_uses_context_without_mutating_session_history(tmp_path: Path) -> None:
    proc = _start_core(tmp_path)
    try:
        _send(proc, 1, "initialize", client_initialize_params("alpha19-test"))
        _read_until(proc, lambda row: row.get("id") == 1)
        _send(
            proc,
            2,
            "session.create",
            {"provider": "mock", "model": "nexus-mock"},
        )
        created = _read_until(proc, lambda row: row.get("id") == 2)
        session_id = created["result"]["sessionId"]

        _send(
            proc,
            3,
            "message.submit",
            {
                "sessionId": session_id,
                "content": "Remember the codename is ORBIT.",
                "provider": "mock",
                "model": "nexus-mock",
            },
        )
        accepted = _read_until(proc, lambda row: row.get("id") == 3)
        task_id = accepted["result"]["taskId"]
        _read_until(
            proc,
            lambda row: row.get("method") == "event"
            and row.get("params", {}).get("task_id") == task_id
            and row.get("params", {}).get("type") == "task.completed",
        )

        question = "What codename did I give you?"
        _send(
            proc,
            4,
            "side.question",
            {
                "sessionId": session_id,
                "question": question,
                "provider": "mock",
                "model": "nexus-mock",
            },
        )
        side = _read_until(proc, lambda row: row.get("id") == 4)["result"]
        assert side["ephemeral"] is True
        assert side["contextMessages"] == 2
        assert question in side["answer"]

        _send(proc, 5, "session.resume", {"sessionId": session_id})
        resumed = _read_until(proc, lambda row: row.get("id") == 5)
        history = resumed["result"]["messages"]
        assert [item["role"] for item in history] == ["user", "assistant"]
        assert all(question not in item["content"] for item in history)
        assert all(side["answer"] not in item["content"] for item in history)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
