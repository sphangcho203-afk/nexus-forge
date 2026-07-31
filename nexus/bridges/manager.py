from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
import os
from pathlib import Path
import shutil
import signal
import time
from typing import Any

from nexus.bridges.models import BridgeAction, BridgeResult, BridgeSpec, BridgeState
from nexus.bridges.parsers import parse_bridge_line
from nexus.bridges.registry import BRIDGE_SPECS, get_bridge_spec
from nexus.bridges.store import BridgeSessionStore
from nexus.utils.redaction import redact

BridgeEventCallback = Callable[[dict[str, Any]], Awaitable[None]]


class AgentBridgeManager:
    """Detect and delegate to installed third-party coding-agent CLIs.

    Authentication remains owned by each external CLI.  NEXUS stores only the
    selected bridge and external session identifiers required for resume.
    """

    def __init__(self, workspace: Path, session_store: BridgeSessionStore, timeout_seconds: int = 1200) -> None:
        self.workspace = workspace.resolve()
        self.session_store = session_store
        self.timeout_seconds = max(30, min(int(timeout_seconds), 7200))

    @staticmethod
    def specs() -> tuple[BridgeSpec, ...]:
        return BRIDGE_SPECS

    def executable(self, spec: BridgeSpec) -> str | None:
        for candidate in spec.executables:
            value = shutil.which(candidate)
            if value:
                return value
        return None

    async def _probe(self, argv: list[str], timeout: float = 6.0) -> tuple[int, str]:
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(self.workspace),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=self._environment(),
            )
            output, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except (OSError, asyncio.TimeoutError) as exc:
            return 127, redact(str(exc))
        text = output.decode("utf-8", errors="replace").strip()
        return int(process.returncode or 0), text[:1200]

    async def _supported_candidate(self, executable: str, candidates: tuple[tuple[str, ...], ...]) -> tuple[str, ...] | None:
        for candidate in candidates:
            code, output = await self._probe([executable, *candidate, "--help"], timeout=4.0)
            lower = output.lower()
            if code == 0 and not any(token in lower for token in ("unknown command", "unrecognized", "invalid option")):
                return candidate
        return None

    async def _status_probe(self, executable: str, candidates: tuple[tuple[str, ...], ...]) -> tuple[int, str]:
        for candidate in candidates:
            code, output = await self._probe([executable, *candidate], timeout=6.0)
            lower = output.lower()
            if not any(token in lower for token in ("unknown command", "unrecognized", "invalid option")):
                return code, output
        return 127, ""

    async def state(self, bridge_id: str, active: str = "native") -> BridgeState:
        spec = get_bridge_spec(bridge_id)
        if spec.id == "native":
            return BridgeState(
                id=spec.id,
                name=spec.name,
                installed=True,
                executable=None,
                version="built-in",
                auth="ready",
                detail=spec.description,
                active=active == spec.id,
                capabilities=list(spec.capabilities),
                actions=["use", "status"],
                supports_resume=spec.supports_resume,
            )
        if spec.handoff_only:
            return BridgeState(
                id=spec.id,
                name=spec.name,
                installed=False,
                executable=None,
                version="research-preview",
                auth="handoff",
                detail=spec.description,
                active=active == spec.id,
                capabilities=list(spec.capabilities),
                actions=["open", "status"],
                supports_resume=False,
                handoff_only=True,
            )
        executable = self.executable(spec)
        if not executable:
            return BridgeState(
                id=spec.id,
                name=spec.name,
                installed=False,
                executable=None,
                version=None,
                auth="missing",
                detail=f"{spec.name} is not installed or is not on PATH.",
                active=active == spec.id,
                capabilities=list(spec.capabilities),
                actions=["status"],
                supports_resume=spec.supports_resume,
            )
        version_result, status_result = await asyncio.gather(
            self._probe([executable, *spec.version_args]),
            self._status_probe(executable, spec.status_candidates) if spec.status_candidates else asyncio.sleep(0, result=(127, "")),
        )
        version_code, version_text = version_result
        status_code, status_text = status_result
        version = version_text.splitlines()[0][:160] if version_code == 0 and version_text else "installed"
        auth = "unknown"
        detail = "Installed. Authentication is managed by the official CLI."
        if spec.status_candidates:
            lower = status_text.lower()
            if status_code == 0:
                auth = "ready"
                detail = status_text.splitlines()[0][:240] if status_text else "Official CLI status passed."
            elif any(token in lower for token in ("not authenticated", "not logged", "login required", "sign in")):
                auth = "login-required"
                detail = status_text.splitlines()[0][:240] if status_text else "Sign in through the official CLI."
            elif status_text:
                detail = status_text.splitlines()[0][:240]
        actions = ["use", "status", "open"]
        if spec.login_candidates:
            actions.append("login")
        if spec.device_login_candidates:
            actions.append("login-device")
        if spec.update_candidates:
            actions.append("update")
        if spec.logout_candidates:
            actions.append("logout")
        return BridgeState(
            id=spec.id,
            name=spec.name,
            installed=True,
            executable=executable,
            version=version,
            auth=auth,
            detail=redact(detail),
            active=active == spec.id,
            capabilities=list(spec.capabilities),
            actions=actions,
            supports_resume=spec.supports_resume,
        )

    async def list_states(self, active: str = "native") -> list[BridgeState]:
        # Agent Hub probes independent CLIs concurrently so one slow vendor
        # command cannot make the whole selector feel frozen.
        return list(await asyncio.gather(*(self.state(spec.id, active) for spec in BRIDGE_SPECS)))

    async def action(self, bridge_id: str, action: str) -> BridgeAction:
        spec = get_bridge_spec(bridge_id)
        action = action.strip().lower()
        if spec.id == "native":
            return BridgeAction(spec.id, action, "notice", label="NEXUS Native", detail="No external login is required.")
        if spec.handoff_only:
            return BridgeAction(
                spec.id,
                action,
                "web",
                label="Open Codex Security",
                detail="Codex Security is an official GitHub-connected research preview, not a local CLI.",
                url="https://chatgpt.com/codex/security",
            )
        executable = self.executable(spec)
        if not executable:
            return BridgeAction(spec.id, action, "missing", label=spec.name, detail="Install the official CLI, then refresh Agent Hub.")
        candidates: tuple[tuple[str, ...], ...]
        if action == "login":
            candidates = spec.login_candidates
        elif action == "login-device":
            candidates = spec.device_login_candidates
        elif action == "logout":
            candidates = spec.logout_candidates
        elif action == "update":
            candidates = spec.update_candidates
        elif action == "open":
            return BridgeAction(spec.id, action, "interactive", (executable, *spec.interactive_args), str(self.workspace), f"Open {spec.name}")
        elif action == "status":
            candidates = spec.status_candidates
        else:
            raise ValueError(f"Unsupported bridge action: {action}")
        candidate = await self._supported_candidate(executable, candidates)
        if not candidate:
            return BridgeAction(spec.id, action, "unsupported", label=spec.name, detail=f"{spec.name} does not expose this action in the detected version.")
        return BridgeAction(
            spec.id,
            action,
            "interactive" if action in {"login", "login-device", "logout", "update"} else "capture",
            (executable, *candidate),
            str(self.workspace),
            f"{action.title()} · {spec.name}",
            (
                "The official CLI will open browser authorization and keep ownership of the account session. "
                "NEXUS does not receive or copy account secrets."
                if action == "login"
                else
                "The official CLI owns this terminal handoff. NEXUS does not receive or copy account credentials."
            ),
        )

    async def run(
        self,
        bridge_id: str,
        prompt: str,
        *,
        nexus_session_id: str,
        model: str | None = None,
        on_event: BridgeEventCallback | None = None,
    ) -> BridgeResult:
        spec = get_bridge_spec(bridge_id)
        if spec.id in {"native", "codex-security"}:
            raise ValueError(f"{spec.name} is not an executable external bridge")
        executable = self.executable(spec)
        if not executable:
            raise FileNotFoundError(f"{spec.name} is not installed or is not on PATH")
        external_session = self.session_store.get(nexus_session_id, bridge_id)
        argv = self._run_argv(spec, executable, prompt, external_session, model)
        # Codex treats any non-TTY stdin as optional prompt context, even when a
        # positional prompt is present.  Under a wrapper/proot bridge this can
        # leave the reader waiting forever for EOF ("Reading additional input
        # from stdin...").  Force the documented stdin prompt mode instead:
        # pass `-`, write the complete prompt, and close the pipe immediately.
        stdin_payload = prompt.encode("utf-8") if spec.id == "codex" else None
        started = time.monotonic()
        if on_event:
            visible_argv = [Path(argv[0]).name, *argv[1:]]
            if visible_argv and visible_argv[-1] == "-":
                visible_argv[-1] = "<stdin-prompt>"
            await on_event({"kind": "started", "bridge": bridge_id, "argv": visible_argv})
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(self.workspace),
            stdin=asyncio.subprocess.PIPE if stdin_payload is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=self._environment(),
            start_new_session=True,
        )
        assert process.stdout is not None
        assert process.stderr is not None
        if stdin_payload is not None:
            assert process.stdin is not None
            try:
                process.stdin.write(stdin_payload)
                await process.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                # The child may reject arguments and exit before consuming the
                # prompt; stderr below will preserve the useful failure reason.
                pass
            finally:
                process.stdin.close()
                with suppress(BrokenPipeError, ConnectionResetError):
                    await process.stdin.wait_closed()
        message_chunks: list[str] = []
        stream_text = ""
        final_text = ""
        captured_session = external_session
        stderr_task = asyncio.create_task(process.stderr.read())
        try:
            async with asyncio.timeout(self.timeout_seconds):
                while True:
                    line = await process.stdout.readline()
                    if not line:
                        break
                    parsed = parse_bridge_line(line.decode("utf-8", errors="replace"))
                    if parsed.get("session_id"):
                        captured_session = str(parsed["session_id"])
                    kind = parsed.get("kind")
                    if kind == "text":
                        text = str(parsed.get("text") or "")
                        mode = str(parsed.get("mode") or "message")
                        if not text:
                            continue
                        if mode == "final":
                            final_text = text
                            # The final result is authoritative. It is rendered
                            # by agent.completed, not emitted again as a delta.
                            continue
                        if mode == "delta":
                            # Support both true fragments and cumulative delta
                            # streams without printing the same prefix twice.
                            if stream_text and text.startswith(stream_text):
                                visible = text[len(stream_text):]
                                stream_text = text
                            else:
                                visible = text
                                stream_text += text
                            if visible and on_event:
                                await on_event({"kind": "text", "text": visible, "bridge": bridge_id})
                            continue
                        if not message_chunks or message_chunks[-1] != text:
                            message_chunks.append(text)
                            if on_event:
                                prefix = "\n" if len(message_chunks) > 1 else ""
                                await on_event({"kind": "text", "text": prefix + text, "bridge": bridge_id})
                    elif kind == "activity" and on_event:
                        await on_event(parsed | {"bridge": bridge_id})
                return_code = await process.wait()
        except (asyncio.CancelledError, TimeoutError):
            self._terminate_process(process)
            with suppress(Exception):
                await process.wait()
            raise
        stderr = (await stderr_task).decode("utf-8", errors="replace").strip()
        duration_ms = int((time.monotonic() - started) * 1000)
        output = (final_text or stream_text or (message_chunks[-1] if message_chunks else "")).strip()
        if return_code != 0:
            detail = redact(stderr or output or f"{spec.name} exited with code {return_code}")
            raise RuntimeError(detail[:2000])
        if captured_session:
            self.session_store.set(nexus_session_id, bridge_id, captured_session)
        if not output:
            output = "External agent completed without returning a textual final response."
        return BridgeResult(
            bridge=bridge_id,
            output=output,
            session_id=captured_session,
            exit_code=return_code,
            duration_ms=duration_ms,
            metadata={"executable": Path(executable).name, "structuredOutput": spec.structured_output, "promptTransport": "stdin" if spec.id == "codex" else "argv"},
        )

    def _run_argv(self, spec: BridgeSpec, executable: str, prompt: str, external_session: str | None, model: str | None) -> list[str]:
        if spec.id == "codex":
            args = [executable, "exec", "--json", "--skip-git-repo-check"]
            if model:
                args.extend(["--model", model])
            if external_session:
                args.extend(["resume", external_session, "-"])
            else:
                args.append("-")
            return args
        if spec.id == "claude":
            args = [executable, "-p", "--output-format", "stream-json", "--verbose"]
            if external_session:
                args.extend(["--resume", external_session])
            if model:
                args.extend(["--model", model])
            args.append(prompt)
            return args
        if spec.id == "cursor":
            args = [executable, "-p", "--output-format", "stream-json"]
            if external_session:
                args.extend(["--resume", external_session])
            if model:
                args.extend(["--model", model])
            args.append(prompt)
            return args
        if spec.id == "hermes":
            args = [executable]
            if external_session:
                args.extend(["--resume", external_session])
            args.extend(["chat", "--quiet", "--source", "nexus"])
            if model:
                args.extend(["--model", model])
            args.extend(["-q", prompt])
            return args
        raise ValueError(f"Unsupported executable bridge: {spec.id}")

    @staticmethod
    def _normalise_output(chunks: list[str]) -> str:
        clean: list[str] = []
        for chunk in chunks:
            text = chunk.strip()
            if not text:
                continue
            if clean and (text == clean[-1] or text.startswith(clean[-1])):
                clean[-1] = text
            else:
                clean.append(text)
        return "\n".join(clean).strip()

    @staticmethod
    def _terminate_process(process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            process.terminate()

    @staticmethod
    def _environment() -> dict[str, str]:
        # Termux/proot wrappers need Android linker, package-prefix, resolver,
        # and runtime variables that do not exist on conventional Linux.  A
        # narrow desktop allow-list made installed CLIs appear executable but
        # fail at process start. Preserve the user's environment on Termux,
        # while stripping shell-function exports that should never cross the
        # process boundary.
        is_termux = bool(os.environ.get("TERMUX_VERSION")) or str(os.environ.get("PREFIX", "")).startswith("/data/data/com.termux/")
        if is_termux:
            env = {
                key: value for key, value in os.environ.items()
                if not key.startswith("BASH_FUNC_") and "\x00" not in key and "\x00" not in value
            }
            home_bin = str(Path.home() / "bin")
            path_parts = [part for part in env.get("PATH", "").split(os.pathsep) if part]
            if home_bin not in path_parts:
                env["PATH"] = os.pathsep.join([home_bin, *path_parts])
            return env

        allowed_prefixes = (
            "LC_", "XDG_", "SSH_", "CODEX_", "CLAUDE_", "CURSOR_", "HERMES_", "NOUS_",
            "OPENAI_", "ANTHROPIC_", "GOOGLE_", "GEMINI_", "OPENROUTER_", "AWS_", "AZURE_",
            "OLLAMA_", "LMSTUDIO_", "MISTRAL_", "GROQ_", "XAI_", "DEEPSEEK_", "GITHUB_", "GH_",
        )
        allowed_names = {
            "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM", "COLORTERM", "LANG", "TMPDIR",
            "BROWSER", "DISPLAY", "WAYLAND_DISPLAY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
            "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
        }
        return {
            key: value
            for key, value in os.environ.items()
            if key in allowed_names or key.startswith(allowed_prefixes)
        }
