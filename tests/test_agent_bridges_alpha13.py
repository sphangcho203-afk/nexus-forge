from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from nexus.bridges.manager import AgentBridgeManager
from nexus.bridges.parsers import parse_bridge_line
from nexus.bridges.store import BridgeSessionStore
from nexus.config.models import NexusConfig
from nexus.tui.commands import resolve_command


def _write_fake_codex(path: Path) -> Path:
    executable = path / "codex"
    executable.write_text(
        """#!/usr/bin/env python3
import json, pathlib, sys
args = sys.argv[1:]
if args == ['--version']:
    print('codex-cli 9.9.9')
elif args[:2] == ['login', 'status']:
    print('Logged in with ChatGPT')
elif args and args[0] == 'login':
    print('Official login flow')
elif args and args[0] == 'exec':
    pathlib.Path(sys.argv[0] + '.argv').write_text(json.dumps(args), encoding='utf-8')
    stdin_text = sys.stdin.read()
    pathlib.Path(sys.argv[0] + '.stdin').write_text(stdin_text, encoding='utf-8')
    if not args or args[-1] != '-':
        print('expected forced stdin prompt marker', file=sys.stderr)
        sys.exit(3)
    print(json.dumps({'type':'thread.started','thread_id':'thread_alpha14'}))
    print(json.dumps({'type':'item.completed','item':{'type':'reasoning','text':'private scratch'}}))
    print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Bridge task complete.'}}))
else:
    print('unsupported', args, file=sys.stderr)
    sys.exit(2)
""",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    return executable


def test_bridge_parser_hides_reasoning_and_keeps_result() -> None:
    internal = parse_bridge_line(json.dumps({"type": "reasoning_delta", "text": "secret chain"}))
    assert internal["kind"] == "internal"
    result = parse_bridge_line(
        json.dumps({"type": "result", "result": "Verified output", "session_id": "session_123456"})
    )
    assert result == {
        "kind": "text",
        "mode": "final",
        "text": "Verified output",
        "event": "result",
        "session_id": "session_123456",
    }


def test_text_bridge_session_id_is_detected() -> None:
    parsed = parse_bridge_line("Session: 20260730_011700_a1b2c3")
    assert parsed["session_id"] == "20260730_011700_a1b2c3"
    assert parsed["kind"] == "meta"


@pytest.mark.asyncio
async def test_codex_bridge_detects_runs_and_maps_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_fake_codex(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    store = BridgeSessionStore(tmp_path / "state" / "bridge-sessions.json")
    manager = AgentBridgeManager(tmp_path, store, timeout_seconds=30)

    state = await manager.state("codex", active="codex")
    assert state.installed is True
    assert state.auth == "ready"
    assert state.active is True
    assert "9.9.9" in (state.version or "")

    events: list[dict[str, object]] = []

    async def on_event(event: dict[str, object]) -> None:
        events.append(event)

    result = await manager.run(
        "codex",
        "Fix the test",
        nexus_session_id="nexus_session",
        on_event=on_event,
    )
    assert result.output == "Bridge task complete."
    assert result.session_id == "thread_alpha14"
    assert store.get("nexus_session", "codex") == "thread_alpha14"
    assert "private scratch" not in result.output
    assert any(event.get("kind") == "text" for event in events)
    assert json.loads((bin_dir / "codex.argv").read_text(encoding="utf-8"))[-1] == "-"
    assert (bin_dir / "codex.stdin").read_text(encoding="utf-8") == "Fix the test"
    assert result.metadata["promptTransport"] == "stdin"


@pytest.mark.asyncio
async def test_codex_resume_uses_forced_stdin_and_closes_the_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_fake_codex(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    store = BridgeSessionStore(tmp_path / "state" / "bridge-sessions.json")
    store.set("nexus_session", "codex", "thread_existing")
    manager = AgentBridgeManager(tmp_path, store, timeout_seconds=5)

    result = await manager.run(
        "codex",
        "Continue the verified mission",
        nexus_session_id="nexus_session",
    )

    argv = json.loads((bin_dir / "codex.argv").read_text(encoding="utf-8"))
    assert argv[-3:] == ["resume", "thread_existing", "-"]
    assert (bin_dir / "codex.stdin").read_text(encoding="utf-8") == "Continue the verified mission"
    assert result.output == "Bridge task complete."


@pytest.mark.asyncio
async def test_actions_never_contain_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_fake_codex(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    manager = AgentBridgeManager(tmp_path, BridgeSessionStore(tmp_path / "bridge.json"))
    action = await manager.action("codex", "login")
    encoded = json.dumps(action.to_dict()).lower()
    assert action.mode == "interactive"
    assert action.argv[-1] == "login"
    assert "token" not in encoded
    assert "password" not in encoded
    assert "api_key" not in encoded


def test_bridge_config_and_commands_are_registered() -> None:
    config = NexusConfig()
    assert config.bridges.active == "native"
    assert resolve_command("/hub") is not None
    assert resolve_command("/agent-login") is not None
    assert resolve_command("/codex-security") is not None


def test_structured_bridge_shapes_are_normalised_without_tool_output() -> None:
    cursor_delta = parse_bridge_line(
        json.dumps(
            {
                "type": "assistant",
                "message": {"role": "assistant", "content": [{"type": "text", "text": "Hello "}]},
                "session_id": "cursor_session_123",
            }
        )
    )
    assert cursor_delta["kind"] == "text"
    assert cursor_delta["mode"] == "delta"
    assert cursor_delta["text"] == "Hello "

    claude_delta = parse_bridge_line(
        json.dumps(
            {
                "type": "stream_event",
                "event": {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "world"},
                },
                "session_id": "claude_session_123",
            }
        )
    )
    assert claude_delta["kind"] == "text"
    assert claude_delta["mode"] == "delta"
    assert claude_delta["text"] == "world"

    cursor_tool = parse_bridge_line(
        json.dumps(
            {
                "type": "tool_call",
                "subtype": "completed",
                "tool_call": {
                    "readToolCall": {
                        "args": {"path": "README.md"},
                        "result": {"success": {"content": "secret workspace contents"}},
                    }
                },
                "session_id": "cursor_session_123",
            }
        )
    )
    assert cursor_tool["kind"] == "activity"
    assert "secret workspace contents" not in json.dumps(cursor_tool)

    private = parse_bridge_line(
        json.dumps(
            {
                "type": "stream_event",
                "event": {
                    "type": "content_block_delta",
                    "delta": {"type": "thinking_delta", "thinking": "private chain"},
                },
            }
        )
    )
    assert private["kind"] == "internal"


def _write_fake_bridge_suite(path: Path) -> None:
    script = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
name = os.path.basename(sys.argv[0])
args = sys.argv[1:]
log = pathlib.Path(sys.argv[0]).with_suffix('.argv')
log.write_text(json.dumps(args), encoding='utf-8')
if args in (['--version'], ['-V']):
    print(name + ' 9.9.9')
    raise SystemExit
if name == 'claude':
    if args[:2] == ['auth', 'status']:
        print('Authenticated')
    elif '-p' in args:
        print(json.dumps({'type':'system','subtype':'init','session_id':'claude_session_123'}))
        print(json.dumps({'type':'assistant','message':{'role':'assistant','content':[{'type':'text','text':'Claude '}]},'session_id':'claude_session_123'}))
        print(json.dumps({'type':'stream_event','event':{'type':'content_block_delta','delta':{'type':'text_delta','text':'complete.'}},'session_id':'claude_session_123'}))
        print(json.dumps({'type':'result','result':'Claude complete.','session_id':'claude_session_123'}))
    else:
        print('Claude interactive')
    raise SystemExit
if name == 'cursor-agent':
    if args and args[0] == 'status':
        print('Authenticated')
    elif '-p' in args:
        print(json.dumps({'type':'system','subtype':'init','session_id':'cursor_session_123'}))
        print(json.dumps({'type':'assistant','message':{'role':'assistant','content':[{'type':'text','text':'Cursor '}]},'session_id':'cursor_session_123'}))
        print(json.dumps({'type':'assistant','message':{'role':'assistant','content':[{'type':'text','text':'complete.'}]},'session_id':'cursor_session_123'}))
        print(json.dumps({'type':'result','subtype':'success','result':'Cursor complete.','session_id':'cursor_session_123'}))
    else:
        print('Cursor interactive')
    raise SystemExit
if name == 'hermes':
    if 'chat' in args:
        print('Hermes complete.')
        print('Session: 20260730_011700_a1b2c3')
    else:
        print('Hermes interactive')
    raise SystemExit
raise SystemExit(2)
'''
    for name in ("claude", "cursor-agent", "hermes"):
        executable = path / name
        executable.write_text(script, encoding="utf-8")
        executable.chmod(0o755)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("bridge", "expected", "external_session"),
    [
        ("claude", "Claude complete.", "claude_session_123"),
        ("cursor", "Cursor complete.", "cursor_session_123"),
        ("hermes", "Hermes complete.", "20260730_011700_a1b2c3"),
    ],
)
async def test_external_bridge_suite_runs_and_resumes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bridge: str,
    expected: str,
    external_session: str,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_fake_bridge_suite(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    store = BridgeSessionStore(tmp_path / "state" / "bridge-sessions.json")
    manager = AgentBridgeManager(tmp_path, store, timeout_seconds=30)
    events: list[dict[str, object]] = []

    async def on_event(event: dict[str, object]) -> None:
        events.append(event)

    first = await manager.run(bridge, "First task", nexus_session_id="nexus_session", on_event=on_event)
    assert first.output == expected
    assert first.session_id == external_session
    assert store.get("nexus_session", bridge) == external_session
    assert any(event.get("kind") == "text" for event in events)

    await manager.run(bridge, "Follow-up", nexus_session_id="nexus_session")
    executable_name = "cursor-agent" if bridge == "cursor" else bridge
    argv = json.loads((bin_dir / executable_name).with_suffix(".argv").read_text(encoding="utf-8"))
    assert external_session in argv
