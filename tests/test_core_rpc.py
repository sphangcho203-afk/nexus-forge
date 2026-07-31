from __future__ import annotations

from nexus.component_integrity import client_initialize_params

import json
import os
from pathlib import Path
import subprocess
import sys
import time


def _read_until(proc: subprocess.Popen[str], predicate, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    seen = []
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise AssertionError(f"core stopped early: {proc.stderr.read()}")
            continue
        payload = json.loads(line)
        seen.append(payload)
        if predicate(payload):
            return payload, seen
    raise AssertionError(f"timed out; messages={seen}")


def test_stdio_rpc_vertical_slice(tmp_path: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    env["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    proc = subprocess.Popen(
        [sys.executable, "-m", "nexus.core_rpc", "--workspace", str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        bufsize=1,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": client_initialize_params("test-client")}) + "\n")
        proc.stdin.flush()
        response, seen = _read_until(proc, lambda p: p.get("id") == 1)
        assert response["result"]["protocolVersion"] == "1.2"
        assert any(item.get("params", {}).get("type") == "core.ready" for item in seen)

        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "session.create", "params": {"provider": "mock", "model": "nexus-mock"}}) + "\n")
        proc.stdin.flush()
        session_response, _ = _read_until(proc, lambda p: p.get("id") == 2)
        session_id = session_response["result"]["sessionId"]

        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "message.submit",
            "params": {
                "sessionId": session_id,
                "content": "Reply with exactly: NEXUS FORGE ONLINE",
                "provider": "mock",
                "model": "nexus-mock",
            },
        }) + "\n")
        proc.stdin.flush()
        submit_response, _ = _read_until(proc, lambda p: p.get("id") == 3)
        task_id = submit_response["result"]["taskId"]
        completed, messages = _read_until(
            proc,
            lambda p: p.get("method") == "event"
            and p.get("params", {}).get("task_id") == task_id
            and p.get("params", {}).get("type") == "task.completed",
        )
        assert completed["params"]["data"]["status"] == "completed"
        event_types = [p.get("params", {}).get("type") for p in messages if p.get("method") == "event"]
        assert "message.accepted" in event_types
        assert "model.delta" in event_types
        assert "model.request.completed" in event_types
        assert "mission.state" in event_types
        mission_snapshots = [
            p["params"]["data"]
            for p in messages
            if p.get("method") == "event" and p.get("params", {}).get("type") == "mission.state"
        ]
        assert mission_snapshots
        assert all("activity" not in snapshot for snapshot in mission_snapshots)

        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 41, "method": "mission.get", "params": {"missionId": task_id}}) + "\n")
        proc.stdin.flush()
        mission_response, _ = _read_until(proc, lambda p: p.get("id") == 41)
        mission = mission_response["result"]
        assert mission["missionId"] == task_id
        assert mission["status"] == "completed"
        assert mission["progressPercent"] == 100
        assert mission["eventCount"] >= 5
        assert mission["lastEventHash"]

        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 42, "method": "mission.events", "params": {"missionId": task_id}}) + "\n")
        proc.stdin.flush()
        events_response, _ = _read_until(proc, lambda p: p.get("id") == 42)
        mission_events = events_response["result"]["events"]
        assert mission_events[0]["type"] == "mission.created"
        assert mission_events[-1]["type"] == "task.completed"
        assert "model.delta" not in {item["type"] for item in mission_events}
        assert [item["sequence"] for item in mission_events] == list(range(1, len(mission_events) + 1))

        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 4, "method": "shutdown", "params": {}}) + "\n")
        proc.stdin.flush()
        shutdown, _ = _read_until(proc, lambda p: p.get("id") == 4)
        assert shutdown["result"]["shutdown"] is True
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
