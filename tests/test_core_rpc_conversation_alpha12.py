from __future__ import annotations

from nexus.component_integrity import client_initialize_params

import json
import os
from pathlib import Path
import subprocess
import sys
import time


def _read_until(proc: subprocess.Popen[str], predicate, timeout: float = 8.0):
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
            return payload, seen
    raise AssertionError(f"timed out; messages={seen}")


def _send(proc: subprocess.Popen[str], payload: dict) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()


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


def _submit_and_complete(proc: subprocess.Popen[str], request_id: int, session_id: str, content: str):
    _send(
        proc,
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "message.submit",
            "params": {
                "sessionId": session_id,
                "content": content,
                "provider": "mock",
                "model": "nexus-mock",
            },
        },
    )
    response, _ = _read_until(proc, lambda row: row.get("id") == request_id)
    task_id = response["result"]["taskId"]
    completed, events = _read_until(
        proc,
        lambda row: row.get("method") == "event"
        and row.get("params", {}).get("task_id") == task_id
        and row.get("params", {}).get("type") in {"task.completed", "task.failed"},
    )
    return completed, events


def test_multi_turn_history_resume_and_named_session(tmp_path: Path) -> None:
    proc = _start_core(tmp_path)
    try:
        _send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": client_initialize_params("test-client")})
        _read_until(proc, lambda row: row.get("id") == 1)
        _send(proc, {"jsonrpc": "2.0", "id": 2, "method": "session.create", "params": {"provider": "mock", "model": "nexus-mock"}})
        created, _ = _read_until(proc, lambda row: row.get("id") == 2)
        session_id = created["result"]["sessionId"]

        completed, _ = _submit_and_complete(proc, 3, session_id, "first question")
        assert completed["params"]["type"] == "task.completed"
        completed, _ = _submit_and_complete(proc, 4, session_id, "follow-up question")
        assert completed["params"]["type"] == "task.completed"

        _send(proc, {"jsonrpc": "2.0", "id": 5, "method": "session.resume", "params": {"sessionId": session_id}})
        resumed, _ = _read_until(proc, lambda row: row.get("id") == 5)
        messages = resumed["result"]["messages"]
        assert [item["role"] for item in messages] == ["user", "assistant", "user", "assistant"]
        assert messages[0]["content"] == "first question"
        assert messages[2]["content"] == "follow-up question"

        _send(proc, {"jsonrpc": "2.0", "id": 6, "method": "session.list", "params": {"limit": 10}})
        listed, _ = _read_until(proc, lambda row: row.get("id") == 6)
        matching = next(item for item in listed["result"]["sessions"] if item["id"] == session_id)
        assert matching["task"] == "first question"
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)


def test_context_mention_event_and_workspace_error_are_typed(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("NEXUS context", encoding="utf-8")
    proc = _start_core(tmp_path)
    try:
        _send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": client_initialize_params("test-client")})
        _read_until(proc, lambda row: row.get("id") == 1)
        _send(proc, {"jsonrpc": "2.0", "id": 2, "method": "session.create", "params": {"provider": "mock", "model": "nexus-mock"}})
        created, _ = _read_until(proc, lambda row: row.get("id") == 2)
        session_id = created["result"]["sessionId"]

        completed, events = _submit_and_complete(proc, 3, session_id, "summarise @README.md")
        assert completed["params"]["type"] == "task.completed"
        event_types = [row.get("params", {}).get("type") for row in events if row.get("method") == "event"]
        assert "context.mentioned" in event_types

        failed, events = _submit_and_complete(proc, 4, session_id, "read @../outside.txt")
        assert failed["params"]["type"] == "task.failed"
        assert failed["params"]["data"]["category"] == "workspace"
        event_types = [row.get("params", {}).get("type") for row in events if row.get("method") == "event"]
        assert "provider.failed" not in event_types
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)


def test_auto_turn_routes_chat_directly_and_engineering_to_agent(tmp_path: Path) -> None:
    proc = _start_core(tmp_path)
    try:
        _send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": client_initialize_params("test-client")})
        _read_until(proc, lambda row: row.get("id") == 1)
        _send(proc, {"jsonrpc": "2.0", "id": 2, "method": "session.create", "params": {"provider": "mock", "model": "nexus-mock"}})
        created, _ = _read_until(proc, lambda row: row.get("id") == 2)
        session_id = created["result"]["sessionId"]

        _send(proc, {
            "jsonrpc": "2.0", "id": 3, "method": "agent.submit",
            "params": {"sessionId": session_id, "task": "hello there", "provider": "mock", "model": "nexus-mock", "agent": "orchestrator", "mode": "auto"},
        })
        accepted, _ = _read_until(proc, lambda row: row.get("id") == 3)
        assert accepted["result"]["route"] == "direct"
        direct_task = accepted["result"]["taskId"]
        _, direct_events = _read_until(
            proc,
            lambda row: row.get("method") == "event"
            and row.get("params", {}).get("task_id") == direct_task
            and row.get("params", {}).get("type") == "task.completed",
        )
        direct_types = [row.get("params", {}).get("type") for row in direct_events if row.get("method") == "event"]
        assert "model.delta" in direct_types
        assert "plan.created" not in direct_types

        _send(proc, {
            "jsonrpc": "2.0", "id": 4, "method": "agent.submit",
            "params": {"sessionId": session_id, "task": "inspect this repository", "provider": "mock", "model": "nexus-mock", "agent": "orchestrator", "mode": "auto"},
        })
        accepted, _ = _read_until(proc, lambda row: row.get("id") == 4)
        assert accepted["result"]["route"] == "agent"
        assert accepted["result"]["kind"] == "inspect"
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
