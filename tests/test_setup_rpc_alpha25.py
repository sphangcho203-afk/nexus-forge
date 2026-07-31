from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from nexus.component_integrity import client_initialize_params


def rpc_call(proc: subprocess.Popen[str], request_id: int, method: str, params: dict | None = None):
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}) + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline()
        assert line
        payload = json.loads(line)
        if payload.get("id") == request_id:
            assert "error" not in payload, payload
            return payload["result"]


def test_native_first_run_setup_is_two_phase(tmp_path: Path) -> None:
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
    )
    try:
        initialized = rpc_call(proc, 1, "initialize", client_initialize_params("test-native"))
        assert initialized["setup"]["current"] is False
        status = rpc_call(proc, 2, "setup.status")
        assert status["agreementAccepted"] is False
        accepted = rpc_call(proc, 3, "setup.accept", {"source": "native-interface"})
        assert accepted["agreementAccepted"] is True
        assert accepted["current"] is False
        completed = rpc_call(proc, 4, "setup.complete", {"source": "native-interface"})
        assert completed["current"] is True
    finally:
        proc.terminate()
        proc.wait(timeout=5)
