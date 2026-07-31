from __future__ import annotations

from pathlib import Path
import os

import pytest

from nexus import __version__
from nexus.component_integrity import (
    COMMAND_SCHEMA,
    COMPONENT_CONTRACT,
    client_initialize_params,
)
from nexus.components import candidate_ui_binaries, component_report
from nexus.config.models import NexusConfig
from nexus.core_rpc.protocol import PROTOCOL_VERSION, RPCError
from nexus.core_rpc.server import NexusCoreServer


@pytest.mark.asyncio
async def test_core_rejects_mixed_native_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nexus.core_rpc.server.ensure_default_config", lambda: None)
    monkeypatch.setattr("nexus.core_rpc.server.load_config", lambda: NexusConfig())
    server = NexusCoreServer(workspace=tmp_path)

    params = client_initialize_params("nexus-ui", version="0.5.0-alpha.10")
    with pytest.raises(RPCError) as caught:
        await server._initialize(params, None)
    assert caught.value.code == -32002
    assert "component mismatch" in caught.value.message.lower()
    assert caught.value.data is not None
    assert "version" in caught.value.data["mismatch"]


@pytest.mark.asyncio
async def test_core_requires_exact_protocol_and_command_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nexus.core_rpc.server.ensure_default_config", lambda: None)
    monkeypatch.setattr("nexus.core_rpc.server.load_config", lambda: NexusConfig())
    server = NexusCoreServer(workspace=tmp_path)

    params = client_initialize_params("nexus-ui")
    params["protocolVersion"] = "0.5"
    params["client"]["commandSchema"] = "stale"
    with pytest.raises(RPCError) as caught:
        await server._initialize(params, None)
    mismatch = caught.value.data["mismatch"]
    assert mismatch["protocol"]["core"] == PROTOCOL_VERSION
    assert mismatch["commands"]["core"] == COMMAND_SCHEMA


@pytest.mark.asyncio
async def test_verified_component_contract_is_returned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nexus.core_rpc.server.ensure_default_config", lambda: None)
    monkeypatch.setattr("nexus.core_rpc.server.load_config", lambda: NexusConfig())
    server = NexusCoreServer(workspace=tmp_path)
    result = await server._initialize(client_initialize_params("nexus-ui"), None)
    assert result["server"]["version"] == __version__
    assert result["protocolVersion"] == PROTOCOL_VERSION
    assert result["commandSchema"] == COMMAND_SCHEMA
    assert result["componentContract"] == COMPONENT_CONTRACT
    assert result["componentIntegrity"] == "verified"


def _fake_binary(path: Path, version: str) -> None:
    path.write_text(f"#!/bin/sh\nprintf '%s\\n' '{version}'\n", encoding="utf-8")
    os.chmod(path, 0o755)


def test_runtime_coupled_binary_wins_over_stale_compatibility_copy(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime-ui"
    stale = tmp_path / "compat-ui"
    _fake_binary(runtime, __version__)
    _fake_binary(stale, "0.5.0-alpha.10")
    report = component_report([(runtime, "active-runtime"), (stale, "compatibility")])
    assert report.status == "verified"
    assert report.active_native == str(runtime)
    assert any(item.version == "0.5.0-alpha.10" and not item.matches_core for item in report.native_candidates)


def test_only_stale_native_binary_is_reported_as_mismatch(tmp_path: Path) -> None:
    stale = tmp_path / "nexus-ui"
    _fake_binary(stale, "0.5.0-alpha.10")
    report = component_report([(stale, "compatibility")])
    assert report.status == "mismatch"
    assert report.active_native is None


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("Windows", "AMD64", "nexus-ui-windows-amd64.exe"),
        ("Windows", "ARM64", "nexus-ui-windows-arm64.exe"),
        ("Darwin", "x86_64", "nexus-ui-darwin-amd64"),
        ("Darwin", "arm64", "nexus-ui-darwin-arm64"),
        ("Linux", "x86_64", "nexus-ui-linux-amd64"),
    ],
)
def test_native_candidate_matches_host_platform(
    monkeypatch: pytest.MonkeyPatch,
    system: str,
    machine: str,
    expected: str,
) -> None:
    monkeypatch.setattr("nexus.components.platform.system", lambda: system)
    monkeypatch.setattr("nexus.components.platform.machine", lambda: machine)
    names = [path.name for path, _source in candidate_ui_binaries()]
    assert expected in names
