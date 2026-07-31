from __future__ import annotations

from nexus.component_integrity import client_initialize_params

import json
import os
from pathlib import Path
import subprocess
import sys
import time


def call(proc: subprocess.Popen[str], request_id: int, method: str, params: dict | None = None, timeout: float = 5.0):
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
        if payload.get("id") == request_id:
            if "error" in payload:
                raise AssertionError(payload["error"])
            return payload["result"]
    raise AssertionError(f"timeout waiting for {method}")


def test_rpc_restores_core_systems(tmp_path: Path):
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
        initialized = call(proc, 1, "initialize", client_initialize_params("test-client"))
        assert initialized["capabilities"]["commands"] is True
        assert initialized["capabilities"]["verticalSlice"] is False
        assert initialized["capabilities"]["canonicalMissionState"] is True
        assert initialized["capabilities"]["missionEventLedger"] is True
        assert initialized["capabilities"]["deterministicReplay"] is True

        commands = call(proc, 2, "commands.list")["commands"]
        names = {item["name"] for item in commands}
        assert len(commands) >= 39
        assert {"/connect", "/credentials", "/models", "/plan", "/run", "/permissions", "/tools", "/audit", "/theme", "/security", "/health", "/repair", "/support"} <= names
        assert all(item["category"] for item in commands)

        providers = call(proc, 3, "provider.list")["providers"]
        provider_names = {item["id"] for item in providers}
        assert {"mock", "gemini", "openrouter"} <= provider_names

        settings = call(proc, 31, "provider.settings.get", {"provider": "openai"})
        assert settings["endpointEditable"] is True
        updated = call(proc, 32, "provider.settings.set", {
            "provider": "openai",
            "baseUrl": "http://127.0.0.1:9999/v1",
            "defaultModel": "local-test-model",
        })
        assert updated["baseUrl"] == "http://127.0.0.1:9999/v1"
        assert updated["defaultModel"] == "local-test-model"

        models = call(proc, 4, "model.list", {"provider": "mock"})["models"]
        assert models[0]["id"] == "nexus-mock"

        permissions = call(proc, 5, "permissions.get")
        assert permissions["mode"] == "balanced"
        assert "autonomous" in permissions["modes"]
        changed = call(proc, 6, "permissions.set", {"mode": "strict"})
        assert changed["mode"] == "strict"

        tools = call(proc, 7, "tool.list")["tools"]
        assert any(item["name"] == "read_file" for item in tools)
        assert {"security_audit", "hash_file", "binary_inspect", "dependency_inventory"} <= {item["name"] for item in tools}
        audit = call(proc, 71, "tool.execute", {"name": "security_audit", "arguments": {"max_files": 20}})
        assert audit["ok"] is True
        agents = call(proc, 8, "agent.list")["agents"]
        assert any(item["id"] == "orchestrator" for item in agents)
        indexed = call(proc, 9, "workspace.index", {"maxFiles": 20})
        assert indexed["ok"] is True

        health = call(proc, 91, "health.check")
        assert health["status"] in {"pass", "warning"}
        assert health["summary"]["fail"] == 0
        repaired = call(proc, 92, "system.repair")
        assert repaired["status"] in {"pass", "warning"}
        support = call(proc, 93, "support.bundle", {"includeCrashes": 0})
        assert Path(support["path"]).exists()
        assert "credentials" in support["privacy"]

        assert call(proc, 10, "shutdown")["shutdown"] is True
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
