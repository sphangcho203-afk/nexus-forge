from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from nexus.bridges.manager import AgentBridgeManager
from nexus.bridges.store import BridgeSessionStore


def _write_cli(path: Path, name: str) -> None:
    executable = path / name
    executable.write_text(
        """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args == ['--version']:
    print(os.path.basename(sys.argv[0]) + ' 1.0')
elif args and args[-1] == '--help':
    print('official command help')
elif args in (['login', 'status'], ['auth', 'status']):
    print('Not logged in')
    raise SystemExit(1)
else:
    print('browser authorization')
""",
        encoding="utf-8",
    )
    executable.chmod(0o755)


@pytest.mark.asyncio
async def test_official_browser_login_commands_are_exact_and_token_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_cli(bin_dir, "codex")
    _write_cli(bin_dir, "claude")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    manager = AgentBridgeManager(tmp_path, BridgeSessionStore(tmp_path / "bridge.json"))

    codex = await manager.action("codex", "login")
    claude = await manager.action("claude", "login")

    assert codex.argv[1:] == ("login",)
    assert claude.argv[1:] == ("auth", "login")
    for action in (codex, claude):
        assert action.mode == "interactive"
        assert "browser" in action.detail.lower()
        encoded = json.dumps(action.to_dict()).lower()
        assert "password" not in encoded
        assert "access_token" not in encoded
        assert "refresh_token" not in encoded


@pytest.mark.asyncio
async def test_codex_device_code_fallback_is_available_for_phone_or_headless_login(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_cli(bin_dir, "codex")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    manager = AgentBridgeManager(tmp_path, BridgeSessionStore(tmp_path / "bridge.json"))

    state = await manager.state("codex")
    action = await manager.action("codex", "login-device")

    assert "login-device" in state.actions
    assert action.argv[1:] == ("login", "--device-auth")
    assert action.mode == "interactive"
