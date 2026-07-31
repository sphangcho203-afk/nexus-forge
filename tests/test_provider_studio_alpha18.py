from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from nexus.auth.store import CredentialStore
from nexus.component_integrity import client_initialize_params
from nexus.config.models import NexusConfig, ProviderConfig
from nexus.providers.catalogue import ModelCatalogue


def _call(proc: subprocess.Popen[str], request_id: int, method: str, params: dict | None = None, timeout: float = 8.0):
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


def test_provider_config_blocks_secret_headers_and_bad_timeout():
    with pytest.raises(ValueError, match="credential store"):
        ProviderConfig(headers={"Authorization": "Bearer leaked"})
    with pytest.raises(ValueError, match="between 5 and 600"):
        ProviderConfig(timeout_seconds=2)


@pytest.mark.asyncio
async def test_custom_provider_live_catalogue_uses_endpoint_headers_and_key(tmp_path: Path):
    observed: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            observed["path"] = self.path
            observed["authorization"] = self.headers.get("Authorization", "")
            observed["profile"] = self.headers.get("X-NEXUS-Profile", "")
            body = json.dumps({"data": [{"id": "forge-code", "name": "Forge Code", "context_length": 131072}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        config = NexusConfig(
            providers={
                "forge-lab": ProviderConfig(
                    display_name="Forge Lab",
                    base_url=f"http://127.0.0.1:{server.server_port}/v1",
                    api_key_env="FORGE_LAB_API_KEY",
                    default_model="forge-code",
                    headers={"X-NEXUS-Profile": "alpha18"},
                )
            }
        )
        credentials = CredentialStore(tmp_path / "auth.json")
        credentials.set("forge-lab", "test-secret")
        models = await ModelCatalogue(config, credentials).list("forge-lab")
        assert [item.id for item in models] == ["forge-code"]
        assert models[0].context_length == 131072
        assert observed == {
            "path": "/v1/models",
            "authorization": "Bearer test-secret",
            "profile": "alpha18",
        }
    finally:
        server.shutdown()
        server.server_close()


def test_core_provider_profile_lifecycle_and_test(tmp_path: Path):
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
        _call(proc, 1, "initialize", client_initialize_params("provider-studio-test"))
        commands = {row["name"] for row in _call(proc, 2, "commands.list")["commands"]}
        assert {"/provider-test", "/provider-add", "/provider-remove"} <= commands

        created = _call(proc, 3, "provider.profile.create", {"name": "forge-lab"})
        assert created["provider"] == "forge-lab"
        assert created["custom"] is True

        updated = _call(
            proc,
            4,
            "provider.settings.set",
            {
                "provider": "forge-lab",
                "baseUrl": "http://127.0.0.1:9/v1",
                "modelsPath": "/catalog/models",
                "chatPath": "/responses",
                "timeoutSeconds": 7,
                "headers": {"X-Profile": "forge"},
                "organization": "org-demo",
                "project": "project-demo",
                "verifySSL": False,
            },
        )
        assert updated["baseUrl"].endswith("/v1")
        assert updated["modelsPath"] == "/catalog/models"
        assert updated["headers"] == {"X-Profile": "forge"}
        assert updated["verifySSL"] is False

        tested = _call(proc, 5, "provider.test", {"provider": "mock"})
        assert tested["ok"] is True
        assert tested["modelCount"] >= 1

        providers = {row["id"]: row for row in _call(proc, 6, "provider.list")["providers"]}
        assert providers["forge-lab"]["state"] in {"needs_key", "configured", "failed"}
        assert providers["mock"]["lastTest"]["ok"] is True

        deleted = _call(proc, 7, "provider.profile.delete", {"provider": "forge-lab"})
        assert deleted["deleted"] is True
        assert "forge-lab" not in {row["id"] for row in _call(proc, 8, "provider.list")["providers"]}
        assert _call(proc, 9, "shutdown")["shutdown"] is True
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
