from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from nexus.component_integrity import client_initialize_params
from nexus.tui.commands import COMMAND_SPECS, command_help


def _call(proc: subprocess.Popen[str], request_id: int, method: str, params: dict | None = None, timeout: float = 12.0):
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}) + "\n")
    proc.stdin.flush()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise AssertionError(proc.stderr.read())
            continue
        payload = json.loads(line)
        if payload.get("id") != request_id:
            continue
        return payload
    raise AssertionError(f"timeout waiting for {method}")


def test_command_catalogue_is_globally_alphabetical():
    names = [spec.name for spec in COMMAND_SPECS]
    assert names == sorted(names)
    help_text = command_help()
    positions = [help_text.index(name) for name in names]
    assert positions == sorted(positions)


def test_custom_provider_failure_is_quarantined_and_cannot_activate(tmp_path: Path):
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
    try:
        assert "result" in _call(proc, 1, "initialize", client_initialize_params("provider-control-alpha24"))
        created = _call(proc, 2, "provider.profile.create", {"name": "broken-lab", "type": "openai_compatible"})["result"]
        assert created["provider"] == "broken-lab"
        _call(proc, 3, "provider.settings.set", {"provider": "broken-lab", "baseUrl": "http://127.0.0.1:9/v1"})

        failed_connect = _call(proc, 4, "provider.connect", {"provider": "broken-lab", "apiKey": "not-a-real-key", "test": True})
        assert "error" in failed_connect

        providers = {row["id"]: row for row in _call(proc, 5, "provider.list")["result"]["providers"]}
        broken = providers["broken-lab"]
        assert broken["state"] == "quarantined"
        assert broken["quarantined"] is True
        assert broken["enabled"] is False

        rejected = _call(proc, 6, "provider.select", {"sessionId": "", "provider": "broken-lab"})
        assert "error" in rejected
        assert "quarantined" in json.dumps(rejected["error"]).lower()

        restored = _call(proc, 7, "provider.profile.restore", {"provider": "broken-lab"})["result"]
        assert restored["quarantined"] is False
        assert restored["enabled"] is True

        quarantined = _call(proc, 8, "provider.profile.quarantine", {"provider": "broken-lab", "reason": "manual safety stop"})["result"]
        assert quarantined["quarantined"] is True
        assert quarantined["quarantineReason"] == "manual safety stop"

        deleted = _call(proc, 9, "provider.profile.delete", {"provider": "broken-lab"})["result"]
        assert deleted["deleted"] is True
        assert _call(proc, 10, "shutdown")["result"]["shutdown"] is True
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
