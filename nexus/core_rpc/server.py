from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timezone
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse
import sys
from typing import Any
from uuid import uuid4

from nexus import __version__
from nexus.agents import roster as agent_roster
from nexus.component_integrity import COMMAND_SCHEMA, COMPONENT_CONTRACT
from nexus.app import build_runtime
from nexus.auth.store import CredentialStore
from nexus.bridges.manager import AgentBridgeManager
from nexus.bridges.registry import get_bridge_spec
from nexus.bridges.store import BridgeSessionStore
from nexus.config.loader import ensure_default_config, get_last_load_report, load_config, save_config
from nexus.config.models import ProviderConfig
from nexus.constants import DEFAULT_BRIDGE_SESSION_PATH, DEFAULT_DB_PATH, DEFAULT_MISSION_DIR, DEFAULT_SESSION_DIR
from nexus.exceptions import (
    NexusError, ProviderError, SessionError, ToolError, ValidationError, WorkspaceError,
)
from nexus.memory.database import MemoryDatabase
from nexus.memory.manager import MemoryManager
from nexus.providers.base import Message
from nexus.providers.catalogue import ModelCatalogue
from nexus.providers.registry import BUILTINS, ProviderRegistry
from nexus.permissions.store import PermissionGrantStore
from nexus.permissions.mission_approval import MissionApprovalAssessment, assess_mission
from nexus.runtime.planner import Planner
from nexus.runtime.conversation import conversation_payload, conversation_slice, provider_history
from nexus.runtime.mentions import context_block, resolve_mentions
from nexus.runtime.capabilities import detect_model_capabilities
from nexus.runtime.intelligence import TaskKind, TaskProfile, analyse_task
from nexus.runtime.mission import MissionLedgerError, MissionStore
from nexus.runtime.brain import build_governed_bridge_prompt
from nexus.runtime.checkpoints import CheckpointManager
from nexus.runtime.crash_reports import write_crash_report
from nexus.runtime.health import repair_local_state, run_health_checks
from nexus.runtime.support import build_support_bundle
from nexus.constants import DEFAULT_CHECKPOINT_DIR
from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session
from nexus.setup import accept_agreement, complete_setup, setup_payload
from nexus.skills import SkillRegistry, SkillRunner
from nexus.runtime.kernel_v4 import COGNITIVE_PROTOCOL
from nexus.runtime.fabric import mission_fabric_report
from nexus.tui.commands import COMMAND_SPECS
from nexus.utils.redaction import redact
from nexus.core_rpc.protocol import (
    PROTOCOL_VERSION,
    EventFactory,
    RPCError,
    error_response,
    event_notification,
    response,
)


AGENTS: tuple[dict[str, object], ...] = tuple(manifest.to_dict() for manifest in agent_roster())


class ApprovalTimeoutError(TimeoutError):
    """Raised when an approval prompt is no longer answered in time."""


class TaskStalledError(TimeoutError):
    """Raised when a background mission stops producing activity."""


class BackgroundTaskError(RuntimeError):
    """Raised when a tracked task escapes its normal failure boundary."""


def _env_seconds(name: str, default: float, minimum: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(minimum, value)


class StdioTransport:
    """Line-delimited JSON transport that never writes logs to stdout."""

    def __init__(self) -> None:
        self._write_lock = asyncio.Lock()

    async def read(self) -> dict[str, Any] | None:
        line = await asyncio.to_thread(sys.stdin.readline)
        if line == "":
            return None
        line = line.strip()
        if not line:
            return {}
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RPCError(-32700, "Parse error", {"detail": str(exc)}) from exc
        if not isinstance(value, dict):
            raise RPCError(-32600, "Invalid request")
        return value

    async def write(self, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        async with self._write_lock:
            await asyncio.to_thread(sys.stdout.write, encoded + "\n")
            await asyncio.to_thread(sys.stdout.flush)


class NexusCoreServer:
    def __init__(self, workspace: Path | None = None, transport: StdioTransport | None = None) -> None:
        ensure_default_config()
        self.workspace = (workspace or Path.cwd()).resolve()
        self.transport = transport or StdioTransport()
        self.config = load_config()
        self.config_report = get_last_load_report()
        self.startup_warnings = [self.config_report.warning] if self.config_report and self.config_report.warning else []
        self.credentials = CredentialStore()
        self.events = EventFactory()
        self.sessions = SessionManager(DEFAULT_SESSION_DIR)
        self.missions = MissionStore(DEFAULT_MISSION_DIR)
        self.memory = MemoryManager(MemoryDatabase(DEFAULT_DB_PATH))
        self.checkpoints = CheckpointManager(DEFAULT_CHECKPOINT_DIR, self.workspace)
        self.bridge_sessions = BridgeSessionStore(DEFAULT_BRIDGE_SESSION_PATH)
        self.bridges = AgentBridgeManager(
            self.workspace,
            self.bridge_sessions,
            timeout_seconds=self.config.bridges.timeout_seconds,
        )
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.task_watchdogs: dict[str, asyncio.Task[None]] = {}
        self.task_context: dict[str, dict[str, str]] = {}
        self.task_activity: dict[str, float] = {}
        self.terminal_tasks: set[str] = set()
        self.pending_approvals: dict[str, dict[str, Any]] = {}
        self.pending_mission_approvals: dict[str, dict[str, Any]] = {}
        self.permission_grants = PermissionGrantStore()
        self.provider_tests: dict[str, dict[str, Any]] = {}
        self.skills = SkillRegistry(Path.home() / ".nexus" / "skills")
        self.approval_timeout_seconds = _env_seconds(
            "NEXUS_APPROVAL_TIMEOUT_SECONDS", 600.0, 1.0
        )
        self.task_stale_seconds = _env_seconds(
            "NEXUS_TASK_STALE_SECONDS", 1_200.0, 5.0
        )
        self.task_max_seconds = _env_seconds(
            "NEXUS_TASK_MAX_SECONDS", 7_200.0, 30.0
        )
        self._stopping = False

    async def emit(
        self,
        event_type: str,
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        payload = data or {}
        if task_id:
            self.task_activity[task_id] = time.monotonic()
            if event_type in {"task.completed", "task.failed", "task.cancelled", "provider.failed"}:
                self.terminal_tasks.add(task_id)
        event = self.events.create(
            event_type,
            session_id=session_id,
            task_id=task_id,
            data=payload,
        )

        mission_state = None
        # Token deltas are transient presentation events. Persisting them would
        # make durable mission ledgers grow with every streamed text fragment
        # while adding no replay value. Canonical state is updated only by
        # durable engineering events.
        if task_id and event_type not in {"mission.state", "model.delta"}:
            try:
                if self.missions.exists(task_id):
                    mission_state = self.missions.append(task_id, event_type, payload)
            except MissionLedgerError as exc:
                warning = self.events.create(
                    "mission.ledger.failed",
                    session_id=session_id,
                    task_id=task_id,
                    data={
                        "message": redact(str(exc)),
                        "action": "Run nexus health and preserve the mission ledger before continuing.",
                    },
                )
                await self.transport.write(event_notification(warning))

        await self.transport.write(event_notification(event))
        if mission_state is not None:
            snapshot = self.events.create(
                "mission.state",
                session_id=session_id,
                task_id=task_id,
                data=mission_state.to_ui_dict(),
            )
            await self.transport.write(event_notification(snapshot))

    def _create_mission(
        self,
        *,
        task_id: str,
        session_id: str,
        task: str,
        provider: str,
        model: str,
        agent: str,
        mode: str,
    ) -> dict[str, Any]:
        state = self.missions.create(
            mission_id=task_id,
            session_id=session_id,
            task_id=task_id,
            task=task,
            provider=provider,
            model=model,
            agent=agent,
            workspace=str(self.workspace),
            permission_mode=self.config.agent.permission_mode,
            mode=mode,
        )
        return state.to_dict()

    async def run(self) -> None:
        while not self._stopping:
            request_id: Any = None
            try:
                request = await self.transport.read()
                if request is None:
                    break
                if not request:
                    continue
                request_id = request.get("id")
                method = request.get("method")
                params = request.get("params") or {}
                if request.get("jsonrpc") != "2.0" or not isinstance(method, str):
                    raise RPCError(-32600, "Invalid request")
                if not isinstance(params, dict):
                    raise RPCError(-32602, "params must be an object")
                result = await self.dispatch(method, params, request_id)
                if request_id is not None and result is not None:
                    await self.transport.write(response(request_id, result))
            except RPCError as exc:
                if request_id is not None:
                    await self.transport.write(error_response(request_id, exc))
            except Exception as exc:  # pragma: no cover - defensive boundary
                safe = redact(str(exc))
                report_path = None
                try:
                    report_path = write_crash_report(exc, component="core-rpc", workspace=self.workspace, context={"request_id": request_id})
                except Exception:
                    report_path = None
                data = {"detail": safe}
                if report_path is not None:
                    data["report"] = str(report_path)
                if request_id is not None:
                    await self.transport.write(
                        error_response(request_id, RPCError(-32603, "Internal error", data))
                    )
                print(f"nexus-core internal error: {safe}", file=sys.stderr, flush=True)

        await self._cancel_all()

    async def dispatch(self, method: str, params: dict[str, Any], request_id: Any) -> Any:
        handlers = {
            "initialize": self._initialize,
            "setup.status": self._setup_status,
            "setup.accept": self._setup_accept,
            "setup.complete": self._setup_complete,
            "commands.list": self._commands_list,
            "system.status": self._status,
            "session.create": self._session_create,
            "session.list": self._session_list,
            "session.resume": self._session_resume,
            "session.fork": self._session_fork,
            "mission.list": self._mission_list,
            "mission.get": self._mission_get,
            "mission.events": self._mission_events,
            "checkpoint.list": self._checkpoint_list,
            "checkpoint.create": self._checkpoint_create,
            "checkpoint.restore": self._checkpoint_restore,
            "model.capabilities": self._model_capabilities,
            "bridge.list": self._bridge_list,
            "bridge.select": self._bridge_select,
            "bridge.action": self._bridge_action,
            "bridge.security": self._bridge_security,
            "message.submit": self._message_submit,
            "side.question": self._side_question,
            "message.cancel": self._message_cancel,
            "plan.submit": self._plan_submit,
            "agent.submit": self._agent_submit,
            "provider.list": self._provider_list,
            "provider.select": self._provider_select,
            "provider.connect": self._provider_connect,
            "provider.disconnect": self._provider_disconnect,
            "provider.settings.get": self._provider_settings_get,
            "provider.settings.set": self._provider_settings_set,
            "provider.test": self._provider_test,
            "provider.profile.create": self._provider_profile_create,
            "provider.profile.delete": self._provider_profile_delete,
            "provider.profile.quarantine": self._provider_profile_quarantine,
            "provider.profile.restore": self._provider_profile_restore,
            "model.list": self._model_list,
            "model.select": self._model_select,
            "permissions.get": self._permissions_get,
            "permissions.set": self._permissions_set,
            "permission.respond": self._permission_respond,
            "mission.approval.respond": self._mission_approval_respond,
            "tool.list": self._tool_list,
            "tool.execute": self._tool_execute,
            "skill.list": self._skill_list,
            "skill.run": self._skill_run,
            "agent.list": self._agent_list,
            "brain.status": self._brain_status,
            "fabric.status": self._fabric_status,
            "memory.list": self._memory_list,
            "workspace.index": self._workspace_index,
            "diagnostics.run": self._diagnostics,
            "health.check": self._health_check,
            "system.repair": self._system_repair,
            "support.bundle": self._support_bundle,
            "shutdown": self._shutdown,
        }
        handler = handlers.get(method)
        if handler is None:
            raise RPCError(-32601, f"Method not found: {method}")
        return await handler(params, request_id)

    async def _initialize(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        requested = str(params.get("protocolVersion", ""))
        client = params.get("client") if isinstance(params.get("client"), dict) else {}
        client_version = str(client.get("version", ""))
        client_schema = str(client.get("commandSchema", ""))
        client_contract = str(client.get("componentContract", ""))

        mismatch: dict[str, dict[str, str]] = {}
        if requested != PROTOCOL_VERSION:
            mismatch["protocol"] = {"core": PROTOCOL_VERSION, "ui": requested or "missing"}
        if client_version != __version__:
            mismatch["version"] = {"core": __version__, "ui": client_version or "missing"}
        if client_schema != COMMAND_SCHEMA:
            mismatch["commands"] = {"core": COMMAND_SCHEMA, "ui": client_schema or "missing"}
        if client_contract != COMPONENT_CONTRACT:
            mismatch["contract"] = {"core": COMPONENT_CONTRACT, "ui": client_contract or "missing"}
        if mismatch:
            raise RPCError(
                -32002,
                "NEXUS component mismatch",
                {
                    "detail": "The Python core and native interface are from different releases. Reinstall one complete NEXUS archive; mixed components are blocked before the interface starts.",
                    "mismatch": mismatch,
                    "action": "Run the exact release installer again, then run: nexus components",
                },
            )
        await self.emit(
            "core.ready",
            data={
                "version": __version__,
                "protocolVersion": PROTOCOL_VERSION,
                "workspace": str(self.workspace),
                "warnings": list(self.startup_warnings),
            },
        )
        return {
            "server": {"name": "nexus-core", "version": __version__},
            "protocolVersion": PROTOCOL_VERSION,
            "commandSchema": COMMAND_SCHEMA,
            "componentContract": COMPONENT_CONTRACT,
            "componentIntegrity": "verified",
            "warnings": list(self.startup_warnings),
            "setup": setup_payload(),
            "capabilities": {
                "streaming": True,
                "cancellation": True,
                "sessions": True,
                "commands": True,
                "providers": True,
                "models": True,
                "planning": True,
                "agentLoop": True,
                "tools": True,
                "memory": True,
                "indexing": True,
                "verticalSlice": False,
                "adaptiveIntelligence": True,
                "taskClassification": True,
                "contextShaping": True,
                "evidenceLedger": True,
                "recoveryPlanning": True,
                "sessionResume": True,
                "sessionFork": True,
                "canonicalMissionState": True,
                "missionEventLedger": True,
                "deterministicReplay": True,
                "checkpoints": True,
                "atomicTransactions": True,
                "modelCapabilities": True,
                "healthChecks": True,
                "componentIntegrity": True,
                "localRepair": True,
                "supportBundles": True,
                "crashReports": True,
                "multiTurnConversation": True,
                "workspaceMentions": True,
                "agentBridges": True,
                "officialExternalAuth": True,
                "bridgeSessionMapping": True,
                "codexSecurityHandoff": True,
                "providerStudio": True,
                "customProviderProfiles": True,
                "liveModelCatalogues": True,
                "semanticLiveStages": True,
                "ephemeralSideQuestions": True,
                "interactiveApprovals": True,
                "repositoryScopedGrants": True,
                "cognitiveKernelV4": True,
                "durableWorkflow": True,
                "specialistHandoffs": True,
                "skillRegistry": True,
                "missionControlViews": True,
            },
        }

    async def _setup_status(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return setup_payload()

    async def _setup_accept(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        source = str(params.get("source") or "native-interface").strip() or "native-interface"
        accept_agreement(source=source, completed=False)
        return setup_payload()

    async def _setup_complete(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        source = str(params.get("source") or "native-interface").strip() or "native-interface"
        try:
            complete_setup(source=source)
        except ValueError as exc:
            raise RPCError(-32602, str(exc)) from exc
        return setup_payload()

    async def _commands_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return {
            "commands": [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "takesArgument": spec.takes_argument,
                    "argumentHint": spec.argument_hint,
                    "aliases": list(spec.aliases),
                    "category": spec.category,
                }
                for spec in COMMAND_SPECS
            ]
        }

    async def _status(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        session_id = str(params.get("sessionId") or "")
        session: Session | None = None
        if session_id:
            with suppress(Exception):
                session = self.sessions.load(session_id)
        provider = session.provider if session else self.config.routing.default_provider
        model = session.model if session else self.config.routing.default_model
        provider_connected = provider == "mock"
        provider_error = ""
        try:
            provider_connected = provider == "mock" or ProviderRegistry(self.config, self.credentials).connected(provider)
        except Exception as exc:
            provider_error = redact(str(exc))
        return {
            "version": __version__,
            "protocolVersion": PROTOCOL_VERSION,
            "workspace": str(self.workspace),
            "provider": provider,
            "model": model,
            "providerConnected": provider_connected,
            "providerError": provider_error,
            "permissionMode": self.config.agent.permission_mode,
            "routingMode": self.config.routing.mode,
            "sessionId": session_id,
            "activeTasks": len(self.tasks),
            "commandCount": len(COMMAND_SPECS),
            "agentCount": len(AGENTS),
            "toolCount": len((await self._tool_list({}, None))["tools"]),
            "startupWarnings": list(self.startup_warnings),
            "activeBridge": self.config.bridges.active,
            "bridgeSessionMappings": self.bridge_sessions.inspect()["mappings"],
            "activeMission": (
                self.missions.state(str(params.get("taskId"))).summary()
                if params.get("taskId") and self.missions.exists(str(params.get("taskId")))
                else None
            ),
        }

    async def _bridge_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        states = await self.bridges.list_states(self.config.bridges.active)
        return {"active": self.config.bridges.active, "bridges": [state.to_dict() for state in states]}

    async def _bridge_select(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        bridge = str(params.get("bridge") or "").strip().lower()
        if bridge == "codex-security":
            raise RPCError(-32602, "Codex Security is a handoff, not a selectable local agent")
        try:
            state = await self.bridges.state(bridge, self.config.bridges.active)
        except ValueError as exc:
            raise RPCError(-32602, str(exc)) from exc
        if bridge != "native" and not state.installed:
            raise RPCError(-32070, f"{state.name} is not installed", {"bridge": bridge, "detail": state.detail})
        self.config.bridges.active = bridge
        save_config(self.config)
        await self.emit("bridge.selected", data={"bridge": bridge, "name": state.name, "auth": state.auth})
        payload = state.to_dict()
        payload["active"] = True
        return payload

    async def _bridge_action(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        bridge = str(params.get("bridge") or self.config.bridges.active).strip().lower()
        action = str(params.get("action") or "status").strip().lower()
        try:
            descriptor = await self.bridges.action(bridge, action)
        except ValueError as exc:
            raise RPCError(-32602, str(exc)) from exc
        return descriptor.to_dict()

    async def _bridge_security(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        descriptor = await self.bridges.action("codex-security", "open")
        return descriptor.to_dict()

    async def _session_create(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider)
        model = str(params.get("model") or self.config.routing.default_model)
        session = Session(
            task=str(params.get("title") or "NEXUS FORGE interactive session"),
            provider=provider,
            model=model,
        )
        self.sessions.save(session)
        await self.emit(
            "session.updated",
            session_id=session.id,
            data={"status": session.status, "provider": provider, "model": model},
        )
        return {"sessionId": session.id, "provider": provider, "model": model}

    async def _session_list(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        limit = max(1, min(int(params.get("limit") or 30), 100))
        rows = self.sessions.list()[:limit]
        return {
            "sessions": [
                {
                    "id": item.id,
                    "task": item.task,
                    "status": item.status,
                    "provider": item.provider,
                    "model": item.model,
                    "createdAt": item.created_at,
                    "events": len(item.events),
                }
                for item in rows
            ]
        }

    async def _session_resume(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        session_id = str(params.get("sessionId") or "").strip()
        if not session_id:
            raise RPCError(-32602, "sessionId is required")
        try:
            session = self.sessions.resume(session_id)
        except Exception as exc:
            raise RPCError(-32040, "Unable to resume session", {"detail": str(exc)}) from exc
        await self.emit("session.updated", session_id=session.id, data={"status": session.status, "resumed": True})
        return {
            "sessionId": session.id,
            "provider": session.provider,
            "model": session.model,
            "status": session.status,
            "messages": conversation_payload(session, exclude_last_user=False, max_messages=200, max_characters=500_000),
        }

    async def _session_fork(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        session_id = str(params.get("sessionId") or "").strip()
        if not session_id:
            raise RPCError(-32602, "sessionId is required")
        try:
            child = self.sessions.fork(session_id, task=str(params.get("title") or "") or None)
        except Exception as exc:
            raise RPCError(-32041, "Unable to fork session", {"detail": str(exc)}) from exc
        await self.emit("session.updated", session_id=child.id, data={"status": child.status, "forkedFrom": session_id})
        return {
            "sessionId": child.id,
            "parentId": session_id,
            "provider": child.provider,
            "model": child.model,
            "messages": conversation_payload(child, exclude_last_user=False, max_messages=200, max_characters=500_000),
        }

    async def _mission_list(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        limit = max(1, min(200, int(params.get("limit") or 50)))
        return {"missions": [state.summary() for state in self.missions.list_states(limit)]}

    async def _mission_get(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        mission_id = str(params.get("missionId") or params.get("taskId") or "").strip()
        if not mission_id:
            raise RPCError(-32602, "missionId is required")
        try:
            return self.missions.state(mission_id, refresh=True).to_dict()
        except MissionLedgerError as exc:
            raise RPCError(-32060, "Mission state is unavailable", {"detail": redact(str(exc))}) from exc

    async def _mission_events(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        mission_id = str(params.get("missionId") or params.get("taskId") or "").strip()
        if not mission_id:
            raise RPCError(-32602, "missionId is required")
        try:
            events = self.missions.events(mission_id)
        except MissionLedgerError as exc:
            raise RPCError(-32060, "Mission ledger is unavailable", {"detail": redact(str(exc))}) from exc
        return {"missionId": mission_id, "events": [event.to_dict() for event in events]}

    async def _checkpoint_list(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        limit = max(1, min(int(params.get("limit") or 30), 100))
        return {"checkpoints": [item.to_dict() for item in self.checkpoints.list(limit)]}

    async def _checkpoint_create(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        paths = params.get("paths") or []
        if not isinstance(paths, list) or not paths:
            raise RPCError(-32602, "paths must be a non-empty array")
        checkpoint = self.checkpoints.create([str(item) for item in paths], label=str(params.get("label") or "manual checkpoint"), session_id=str(params.get("sessionId") or "") or None)
        return checkpoint.to_dict()

    async def _checkpoint_restore(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        checkpoint_id = str(params.get("checkpointId") or "").strip()
        if not checkpoint_id:
            raise RPCError(-32602, "checkpointId is required")
        try:
            result = self.checkpoints.restore(checkpoint_id)
        except Exception as exc:
            raise RPCError(-32042, "Unable to restore checkpoint", {"detail": str(exc)}) from exc
        await self.emit("checkpoint.restored", data=result)
        return result

    async def _model_capabilities(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider)
        model = str(params.get("model") or self.config.routing.default_model)
        return detect_model_capabilities(provider, model).to_dict()

    @staticmethod
    def _name_session(session: Session, content: str) -> None:
        current = session.task.strip().lower()
        if current and current != "nexus forge interactive session":
            return
        title = " ".join(content.strip().split())
        if len(title) > 96:
            title = title[:95].rstrip() + "…"
        session.task = title or "Untitled conversation"

    async def _message_submit(self, params: dict[str, Any], request_id: Any) -> None:
        content = str(params.get("content") or "").strip()
        if not content:
            raise RPCError(-32602, "Message content is required")
        session_id = str(params.get("sessionId") or "")
        if not session_id:
            raise RPCError(-32602, "sessionId is required")
        provider, model = self._resolve_provider_model(params, session_id)
        try:
            session = self.sessions.load(session_id)
            self._name_session(session, content)
            self.sessions.append(session, "user_message", {"content": content, "mode": "chat"})
        except Exception as exc:
            raise RPCError(-32040, "Unable to update session", {"detail": str(exc)}) from exc
        task_id = f"task_{uuid4().hex[:12]}"
        self._create_mission(
            task_id=task_id, session_id=session_id, task=content, provider=provider, model=model,
            agent="orchestrator", mode="chat",
        )

        await self.transport.write(
            response(
                request_id,
                {"accepted": True, "taskId": task_id, "sessionId": session_id},
            )
        )
        await self.emit(
            "message.accepted",
            session_id=session_id,
            task_id=task_id,
            data={"content": content, "status": "SENT"},
        )
        task = asyncio.create_task(
            self._run_message(
                task_id=task_id,
                session_id=session_id,
                content=content,
                provider=provider,
                model=model,
            )
        )
        self._track_task(task_id, task, session_id=session_id, provider=provider, model=model)
        return None

    async def _side_question(
        self, params: dict[str, Any], _request_id: Any
    ) -> dict[str, Any]:
        """Answer an ephemeral question without changing task or session state."""
        question = str(params.get("question") or "").strip()
        session_id = str(params.get("sessionId") or "").strip()
        if not question:
            raise RPCError(-32602, "question is required")
        if not session_id:
            raise RPCError(-32602, "sessionId is required")
        provider, model = self._resolve_provider_model(params, session_id)
        try:
            session = self.sessions.load(session_id)
        except Exception as exc:
            raise RPCError(
                -32040, "Unable to read session context", {"detail": str(exc)}
            ) from exc

        context = conversation_slice(
            session,
            max_messages=24,
            max_characters=32_000,
            exclude_last_user=False,
        )
        history = [
            Message(
                "system",
                (
                    "You are the NEXUS quick side-question panel. Answer briefly "
                    "using the supplied conversation context. You have no tool "
                    "access in this panel. Do not claim to inspect files, run "
                    "commands, or change the active task."
                ),
            )
        ]
        if context.omitted:
            history.append(
                Message(
                    "system",
                    f"{context.omitted} older conversation message(s) were omitted.",
                )
            )
        history.extend(context.messages)
        history.append(Message("user", question))

        try:
            router, _, _, _ = build_runtime(
                self.config,
                self.workspace,
                provider,
                model,
                approver=None,
                credentials=self.credentials,
            )
            answer = await router.complete(history, temperature=0.1)
        except Exception as exc:
            raise RPCError(
                -32030,
                "Side question failed",
                {"detail": redact(str(exc)), "provider": provider, "model": model},
            ) from exc
        return {
            "answer": answer.content,
            "provider": answer.provider,
            "model": answer.model,
            "ephemeral": True,
            "contextMessages": len(context.messages),
            "contextOmitted": context.omitted,
        }

    async def _plan_submit(self, params: dict[str, Any], request_id: Any) -> None:
        task_text = str(params.get("task") or "").strip()
        session_id = str(params.get("sessionId") or "")
        if not task_text or not session_id:
            raise RPCError(-32602, "task and sessionId are required")
        provider, model = self._resolve_provider_model(params, session_id)
        try:
            session = self.sessions.load(session_id)
            self._name_session(session, task_text)
            self.sessions.append(session, "user_message", {"content": task_text, "mode": "plan"})
        except Exception as exc:
            raise RPCError(-32040, "Unable to update session", {"detail": str(exc)}) from exc
        task_id = f"plan_{uuid4().hex[:12]}"
        self._create_mission(
            task_id=task_id, session_id=session_id, task=task_text, provider=provider, model=model,
            agent="planner", mode="plan",
        )
        await self.transport.write(response(request_id, {"accepted": True, "taskId": task_id}))
        task = asyncio.create_task(self._run_plan(task_id, session_id, task_text, provider, model))
        self._track_task(task_id, task, session_id=session_id, provider=provider, model=model)
        return None

    async def _agent_submit(self, params: dict[str, Any], request_id: Any) -> None:
        task_text = str(params.get("task") or "").strip()
        session_id = str(params.get("sessionId") or "")
        if not task_text or not session_id:
            raise RPCError(-32602, "task and sessionId are required")
        provider, model = self._resolve_provider_model(params, session_id)
        agent = str(params.get("agent") or "orchestrator").strip()
        turn_mode = str(params.get("mode") or "agent").strip().lower()
        selected_bridge = str(params.get("bridge") or self.config.bridges.active or "native").strip().lower()
        if selected_bridge != "native":
            # Do not execute status/version probes before every delegated turn.
            # Agent Hub owns explicit readiness checks; task execution only needs
            # a supported bridge and an executable on PATH. Authentication
            # failures are then reported by the official CLI with a recovery
            # action instead of making every prompt wait for duplicate probes.
            try:
                bridge_spec = get_bridge_spec(selected_bridge)
            except ValueError as exc:
                raise RPCError(-32602, str(exc)) from exc
            if bridge_spec.handoff_only:
                raise RPCError(
                    -32602,
                    f"{bridge_spec.name} is a web handoff, not an executable agent bridge",
                    {"bridge": selected_bridge, "action": "/codex-security"},
                )
            bridge_executable = self.bridges.executable(bridge_spec)
            if not bridge_executable:
                raise RPCError(
                    -32070,
                    f"{bridge_spec.name} is not installed",
                    {"bridge": selected_bridge, "detail": "Install the official CLI, then refresh /hub."},
                )
            try:
                session = self.sessions.load(session_id)
                self._name_session(session, task_text)
                self.sessions.append(
                    session,
                    "user_message",
                    {"content": task_text, "mode": "bridge", "agent": selected_bridge},
                )
            except Exception as exc:
                raise RPCError(-32040, "Unable to update session", {"detail": str(exc)}) from exc
            task_id = f"bridge_{uuid4().hex[:12]}"
            self._create_mission(
                task_id=task_id, session_id=session_id, task=task_text, provider=selected_bridge, model=model,
                agent=selected_bridge, mode="bridge",
            )
            await self.transport.write(
                response(
                    request_id,
                    {
                        "accepted": True,
                        "taskId": task_id,
                        "route": "bridge",
                        "kind": "external-agent",
                        "agent": selected_bridge,
                    },
                )
            )
            task = asyncio.create_task(
                self._run_bridge_task(task_id, session_id, task_text, selected_bridge, model)
            )
            self._track_task(
                task_id,
                task,
                session_id=session_id,
                provider=selected_bridge,
                model=model,
            )
            return None
        profile = analyse_task(task_text, requested_agent=agent, ceiling=max(self.config.agent.max_iterations, 18))
        direct = turn_mode == "auto" and profile.kind in {TaskKind.CHAT, TaskKind.EXPLAIN}
        try:
            session = self.sessions.load(session_id)
            self._name_session(session, task_text)
            self.sessions.append(
                session,
                "user_message",
                {"content": task_text, "mode": "chat" if direct else "agent", "agent": profile.agent},
            )
        except Exception as exc:
            raise RPCError(-32040, "Unable to update session", {"detail": str(exc)}) from exc
        task_id = f"turn_{uuid4().hex[:12]}"
        self._create_mission(
            task_id=task_id, session_id=session_id, task=task_text, provider=provider, model=model,
            agent=profile.agent, mode="direct" if direct else "agent",
        )
        await self.transport.write(
            response(
                request_id,
                {
                    "accepted": True,
                    "taskId": task_id,
                    "route": "direct" if direct else "agent",
                    "kind": profile.kind.value,
                    "agent": profile.agent,
                },
            )
        )
        if direct:
            task = asyncio.create_task(
                self._run_direct_turn(task_id, session_id, task_text, provider, model, profile)
            )
        else:
            task = asyncio.create_task(
                self._run_agent(task_id, session_id, task_text, provider, model, profile.agent, profile)
            )
        self._track_task(task_id, task, session_id=session_id, provider=provider, model=model)
        return None

    def _resolve_provider_model(self, params: dict[str, Any], session_id: str) -> tuple[str, str]:
        provider = str(params.get("provider") or "")
        model = str(params.get("model") or "")
        if session_id:
            with suppress(Exception):
                session = self.sessions.load(session_id)
                provider = provider or session.provider
                model = model or session.model
        return (
            provider or self.config.routing.default_provider,
            model or self.config.routing.default_model,
        )

    def _track_task(
        self,
        task_id: str,
        task: asyncio.Task[None],
        *,
        session_id: str,
        provider: str,
        model: str,
    ) -> None:
        self.tasks[task_id] = task
        self.task_context[task_id] = {
            "session_id": session_id,
            "provider": provider,
            "model": model,
        }
        self.task_activity[task_id] = time.monotonic()
        watchdog = asyncio.create_task(
            self._watch_task(task_id, task, session_id, provider, model)
        )
        self.task_watchdogs[task_id] = watchdog
        task.add_done_callback(
            lambda completed, task_id=task_id: self._task_done(task_id, completed)
        )

    def _task_done(self, task_id: str, task: asyncio.Task[None]) -> None:
        self.tasks.pop(task_id, None)
        watchdog = self.task_watchdogs.pop(task_id, None)
        if watchdog is not None and not watchdog.done():
            watchdog.cancel()
        context = self.task_context.pop(task_id, {})
        self.task_activity.pop(task_id, None)
        was_terminal = task_id in self.terminal_tasks
        self.terminal_tasks.discard(task_id)
        if task.cancelled() or was_terminal:
            return
        with suppress(asyncio.CancelledError):
            error = task.exception()
            if error is not None:
                asyncio.create_task(
                    self._recover_unhandled_task(
                        task_id,
                        context.get("session_id", ""),
                        context.get("provider", "unknown"),
                        context.get("model", "unknown"),
                        error,
                    )
                )

    async def _recover_unhandled_task(
        self,
        task_id: str,
        session_id: str,
        provider: str,
        model: str,
        error: BaseException,
    ) -> None:
        if not session_id:
            return
        if isinstance(error, (ApprovalTimeoutError, TaskStalledError)):
            exc: Exception = error
        else:
            exc = BackgroundTaskError(str(error))
        try:
            await self._emit_failure(task_id, session_id, provider, model, exc, False)
        finally:
            self.terminal_tasks.discard(task_id)

    async def _watch_task(
        self,
        task_id: str,
        task: asyncio.Task[None],
        session_id: str,
        provider: str,
        model: str,
    ) -> None:
        started = time.monotonic()
        poll_seconds = min(5.0, max(0.25, self.task_stale_seconds / 8.0))
        try:
            while not task.done():
                await asyncio.sleep(poll_seconds)
                now = time.monotonic()
                inactive_for = now - self.task_activity.get(task_id, started)
                elapsed = now - started
                reason = ""
                if elapsed >= self.task_max_seconds:
                    reason = f"Task exceeded the {self.task_max_seconds:.0f}-second execution limit."
                elif inactive_for >= self.task_stale_seconds:
                    reason = f"Task produced no activity for {self.task_stale_seconds:.0f} seconds."
                if not reason:
                    continue
                error = TaskStalledError(
                    f"{reason} Nexus stopped it instead of leaving the interface on THINKING forever."
                )
                await self.emit(
                    "task.watchdog.triggered",
                    session_id=session_id,
                    task_id=task_id,
                    data={
                        "message": str(error),
                        "inactiveSeconds": round(inactive_for, 1),
                        "elapsedSeconds": round(elapsed, 1),
                    },
                )
                await self._emit_failure(task_id, session_id, provider, model, error, False)
                task.cancel()
                return
        except asyncio.CancelledError:
            return

    async def _request_mission_approval(
        self,
        *,
        task_id: str,
        session_id: str,
        provider: str,
        model: str,
        assessment: MissionApprovalAssessment,
        strict_available: bool,
    ) -> str | None:
        await self.emit(
            "mission.scope.assessed",
            session_id=session_id,
            task_id=task_id,
            data=assessment.to_dict(),
        )
        if not assessment.requires_approval:
            await self.emit(
                "mission.approval.skipped",
                session_id=session_id,
                task_id=task_id,
                data={
                    "scale": assessment.scale.value,
                    "reason": "Mission is below the large-task checkpoint threshold.",
                    "permissionMode": self.config.agent.permission_mode,
                },
            )
            return self.config.agent.permission_mode

        approval_id = f"mission_approval_{uuid4().hex[:12]}"
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self.pending_mission_approvals[approval_id] = {
            "future": future,
            "task_id": task_id,
            "session_id": session_id,
            "provider": provider,
            "model": model,
            "strict_available": strict_available,
            "assessment": assessment,
        }
        await self.emit(
            "mission.approval.requested",
            session_id=session_id,
            task_id=task_id,
            data={
                "approvalId": approval_id,
                **assessment.to_dict(),
                "workspace": str(self.workspace),
                "provider": provider,
                "model": model,
                "strictAvailable": strict_available,
                "persistentAllowed": False,
            },
        )
        try:
            try:
                decision = await asyncio.wait_for(
                    asyncio.shield(future), timeout=self.approval_timeout_seconds
                )
            except TimeoutError as exc:
                if not future.done():
                    future.cancel()
                await self.emit(
                    "mission.approval.expired",
                    session_id=session_id,
                    task_id=task_id,
                    data={
                        "approvalId": approval_id,
                        "timeoutSeconds": self.approval_timeout_seconds,
                        "message": "Mission approval expired before a response was received.",
                    },
                )
                raise ApprovalTimeoutError(
                    f"Mission approval expired after {self.approval_timeout_seconds:.0f} seconds."
                ) from exc
        finally:
            self.pending_mission_approvals.pop(approval_id, None)

        if decision == "deny":
            await self._emit_cancelled(task_id, session_id)
            return None
        if decision == "approve_strict":
            return "strict"
        return self.config.agent.permission_mode

    async def _run_bridge_task(
        self,
        task_id: str,
        session_id: str,
        content: str,
        bridge: str,
        model: str,
    ) -> None:
        profile = analyse_task(
            content,
            requested_agent=bridge,
            ceiling=max(self.config.agent.max_iterations, 18),
        )
        await self.emit(
            "task.classified",
            session_id=session_id,
            task_id=task_id,
            data={
                "kind": profile.kind.value,
                "complexity": profile.complexity.value,
                "agent": bridge,
                "confidence": profile.confidence,
                "iterationBudget": 0,
                "contextBudget": profile.context_budget,
                "signals": [*profile.signals, "preferred-agent"],
                "route": "bridge",
            },
        )
        mission_mode = await self._request_mission_approval(
            task_id=task_id,
            session_id=session_id,
            provider=bridge,
            model=model or "agent-default",
            assessment=assess_mission(content, profile),
            strict_available=False,
        )
        if mission_mode is None:
            return
        await self.emit(
            "bridge.started",
            session_id=session_id,
            task_id=task_id,
            data={"bridge": bridge, "model": model, "task": content},
        )
        await self.emit(
            "model.request.started",
            session_id=session_id,
            task_id=task_id,
            data={"provider": bridge, "model": model or "agent-default"},
        )

        streamed: list[str] = []

        async def on_bridge_event(event: dict[str, Any]) -> None:
            kind = str(event.get("kind") or "")
            if kind == "text":
                text = str(event.get("text") or "")
                if text:
                    streamed.append(text)
                    await self.emit(
                        "model.delta",
                        session_id=session_id,
                        task_id=task_id,
                        data={"text": text},
                    )
            elif kind == "activity":
                await self.emit(
                    "bridge.activity",
                    session_id=session_id,
                    task_id=task_id,
                    data={
                        "bridge": bridge,
                        "label": str(event.get("label") or "External activity"),
                        "status": str(event.get("status") or "running"),
                        "event": str(event.get("event") or ""),
                    },
                )

        try:
            governed_prompt = build_governed_bridge_prompt(content, bridge, str(self.workspace))
            await self.emit(
                "brain.initialized",
                session_id=session_id,
                task_id=task_id,
                data={
                    "protocol": "NEXUS_GOVERNED_BRIDGE_V3",
                    "agent": bridge,
                    "workstreams": 1,
                    "invariants": 6,
                    "progressPercent": 5,
                    "route": "bridge",
                },
            )
            result = await self.bridges.run(
                bridge,
                governed_prompt,
                nexus_session_id=session_id,
                model=None,
                on_event=on_bridge_event,
            )
            session = self.sessions.load(session_id)
            self.sessions.append(
                session,
                "assistant_message",
                {
                    "content": result.output,
                    "bridge": bridge,
                    "external_session_id": result.session_id,
                    "duration_ms": result.duration_ms,
                },
            )
            await self.emit(
                "model.request.completed",
                session_id=session_id,
                task_id=task_id,
                data={"characters": len(result.output), "bridge": bridge},
            )
            await self.emit(
                "agent.completed",
                session_id=session_id,
                task_id=task_id,
                data={
                    "content": result.output,
                    "agent": bridge,
                    "bridge": bridge,
                    "externalSessionId": result.session_id,
                    "durationMs": result.duration_ms,
                },
            )
            await self.emit(
                "task.completed",
                session_id=session_id,
                task_id=task_id,
                data={"status": "DONE", "bridge": bridge},
            )
        except asyncio.CancelledError:
            await self.emit(
                "task.cancelled",
                session_id=session_id,
                task_id=task_id,
                data={"status": "CANCELLED", "bridge": bridge},
            )
            raise
        except Exception as exc:
            message = redact(str(exc))
            with suppress(Exception):
                session = self.sessions.load(session_id)
                self.sessions.append(session, "bridge_failed", {"bridge": bridge, "message": message})
            await self.emit(
                "task.failed",
                session_id=session_id,
                task_id=task_id,
                data={
                    "category": "external-agent",
                    "bridge": bridge,
                    "message": message,
                    "action": "/agent-status or /agent-login",
                },
            )

    async def _run_direct_turn(
        self,
        task_id: str,
        session_id: str,
        content: str,
        provider: str,
        model: str,
        profile: Any,
    ) -> None:
        await self.emit(
            "task.classified",
            session_id=session_id,
            task_id=task_id,
            data={
                "kind": profile.kind.value,
                "complexity": profile.complexity.value,
                "agent": profile.agent,
                "confidence": profile.confidence,
                "iterationBudget": 1,
                "contextBudget": profile.context_budget,
                "signals": list(profile.signals),
                "route": "direct",
            },
        )
        await self._run_message(
            task_id=task_id,
            session_id=session_id,
            content=content,
            provider=provider,
            model=model,
        )

    async def _run_message(
        self,
        *,
        task_id: str,
        session_id: str,
        content: str,
        provider: str,
        model: str,
    ) -> None:
        emitted = 0
        chunks: list[str] = []
        try:
            session = self.sessions.load(session_id)
            mentions = resolve_mentions(content, self.workspace)
            attached = context_block(mentions)
            history = provider_history(
                session,
                system_prompt="You are NEXUS FORGE. Answer precisely. Never claim tools or files were used without evidence.",
                current_user=content,
                attached_context=attached,
            )
            if mentions:
                await self.emit(
                    "context.mentioned",
                    session_id=session_id,
                    task_id=task_id,
                    data={"files": [item.path for item in mentions]},
                )
            await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "THINKING"})
            await self.emit(
                "model.request.started",
                session_id=session_id,
                task_id=task_id,
                data={"provider": provider, "model": model},
            )
            router, _, _, _ = build_runtime(
                self.config,
                self.workspace,
                provider,
                model,
                approver=None,
                credentials=self.credentials,
            )
            await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "STREAMING"})
            async for chunk in router.stream(history):
                emitted += len(chunk)
                chunks.append(chunk)
                await self.emit("model.delta", session_id=session_id, task_id=task_id, data={"text": chunk})
                if provider == "mock":
                    await asyncio.sleep(0.018)
            assistant_text = "".join(chunks)
            session = self.sessions.load(session_id)
            self.sessions.append(session, "assistant_message", {"content": assistant_text, "mode": "chat"})
            session.status = "completed"
            self.sessions.save(session)
            await self.emit(
                "model.request.completed",
                session_id=session_id,
                task_id=task_id,
                data={"provider": provider, "model": model, "characters": emitted},
            )
            await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "DONE"})
            await self.emit("task.completed", session_id=session_id, task_id=task_id, data={"status": "completed"})
        except asyncio.CancelledError:
            await self._emit_cancelled(task_id, session_id)
            raise
        except Exception as exc:
            await self._emit_failure(task_id, session_id, provider, model, exc, emitted > 0)

    async def _run_plan(self, task_id: str, session_id: str, task_text: str, provider: str, model: str) -> None:
        await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "PLANNING"})
        try:
            router, _, _, _ = build_runtime(
                self.config,
                self.workspace,
                provider,
                model,
                credentials=self.credentials,
            )
            plan = await Planner(router).plan(task_text)
            session = self.sessions.load(session_id)
            self.sessions.append(session, "assistant_message", {"content": json.dumps(plan, ensure_ascii=False, indent=2), "mode": "plan"})
            session.status = "completed"
            self.sessions.save(session)
            await self.emit("plan.created", session_id=session_id, task_id=task_id, data={"plan": plan})
            await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "DONE"})
            await self.emit("task.completed", session_id=session_id, task_id=task_id, data={"status": "completed"})
        except asyncio.CancelledError:
            await self._emit_cancelled(task_id, session_id)
            raise
        except Exception as exc:
            await self._emit_failure(task_id, session_id, provider, model, exc, False)

    async def _run_agent(
        self,
        task_id: str,
        session_id: str,
        task_text: str,
        provider: str,
        model: str,
        agent: str = "orchestrator",
        profile: TaskProfile | None = None,
    ) -> None:
        profile = profile or analyse_task(
            task_text,
            requested_agent=agent,
            ceiling=max(self.config.agent.max_iterations, 18),
        )
        mission_mode = await self._request_mission_approval(
            task_id=task_id,
            session_id=session_id,
            provider=provider,
            model=model,
            assessment=assess_mission(task_text, profile),
            strict_available=True,
        )
        if mission_mode is None:
            return
        await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "UNDERSTANDING"})
        try:
            async def approve(description: str) -> bool:
                tool_match = re.match(r"Run ([a-zA-Z0-9_.-]+)\b", description)
                risk_match = re.search(r"\[risk=([a-z_]+)\]\s*$", description)
                tool = tool_match.group(1) if tool_match else "unknown"
                risk = risk_match.group(1) if risk_match else "workspace_write"
                if self.permission_grants.allows(self.workspace, tool, risk):
                    await self.emit(
                        "permission.resolved",
                        session_id=session_id,
                        task_id=task_id,
                        data={"tool": tool, "risk": risk, "decision": "repo_grant"},
                    )
                    return True

                approval_id = f"approval_{uuid4().hex[:12]}"
                future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
                summary = redact(re.sub(r"\s*\[risk=[a-z_]+\]\s*$", "", description))
                self.pending_approvals[approval_id] = {
                    "future": future,
                    "task_id": task_id,
                    "session_id": session_id,
                    "tool": tool,
                    "risk": risk,
                }
                await self.emit(
                    "permission.requested",
                    session_id=session_id,
                    task_id=task_id,
                    data={
                        "approvalId": approval_id,
                        "tool": tool,
                        "risk": risk,
                        "summary": summary[:500],
                        "workspace": str(self.workspace),
                        "scope": "this repository",
                        "persistentAllowed": risk not in {"system_change", "destructive", "sensitive"},
                    },
                )
                try:
                    try:
                        return await asyncio.wait_for(
                            asyncio.shield(future), timeout=self.approval_timeout_seconds
                        )
                    except TimeoutError as exc:
                        if not future.done():
                            future.cancel()
                        await self.emit(
                            "permission.expired",
                            session_id=session_id,
                            task_id=task_id,
                            data={
                                "approvalId": approval_id,
                                "tool": tool,
                                "risk": risk,
                                "timeoutSeconds": self.approval_timeout_seconds,
                                "message": "Tool approval expired before a response was received.",
                            },
                        )
                        raise ApprovalTimeoutError(
                            f"Tool approval expired after {self.approval_timeout_seconds:.0f} seconds."
                        ) from exc
                finally:
                    self.pending_approvals.pop(approval_id, None)

            _, _, _, orchestrator = build_runtime(
                self.config,
                self.workspace,
                provider,
                model,
                approver=approve,
                credentials=self.credentials,
                permission_mode=mission_mode,
            )
            loop = asyncio.get_running_loop()

            def status(message: str) -> None:
                loop.create_task(
                    self.emit(
                        "step.started",
                        session_id=session_id,
                        task_id=task_id,
                        data={"message": str(message), "agent": agent},
                    )
                )

            async def agent_event(event_type: str, data: dict[str, Any]) -> None:
                if event_type == "stage":
                    phase = str(data.get("phase") or "ACTING")
                    await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": phase})
                    await self.emit("step.started", session_id=session_id, task_id=task_id, data={"message": str(data.get("message") or phase), "agent": agent})
                    return
                await self.emit(event_type, session_id=session_id, task_id=task_id, data={**data, "agent": agent})

            await self.emit("agent.started", session_id=session_id, task_id=task_id, data={"agent": agent, "task": task_text})
            session = self.sessions.load(session_id)
            mentions = resolve_mentions(task_text, self.workspace)
            if mentions:
                await self.emit(
                    "context.mentioned",
                    session_id=session_id,
                    task_id=task_id,
                    data={"files": [item.path for item in mentions]},
                )
            session = await orchestrator.run(
                task_text,
                provider,
                model,
                auto_approve=mission_mode == "autonomous",
                on_status=status,
                on_event=agent_event,
                agent=agent,
                session=session,
                mentioned_context=[item.to_dict() for item in mentions],
            )
            final = next(
                (
                    str(event.data.get("content", ""))
                    for event in reversed(session.events)
                    if event.type == "final"
                ),
                "",
            )
            await self.emit(
                "agent.completed",
                session_id=session_id,
                task_id=task_id,
                data={"content": final or "Agent completed without a final message."},
            )
            await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "DONE"})
            await self.emit("task.completed", session_id=session_id, task_id=task_id, data={"status": "completed"})
        except asyncio.CancelledError:
            await self._emit_cancelled(task_id, session_id)
            raise
        except Exception as exc:
            await self._emit_failure(task_id, session_id, provider, model, exc, False)

    async def _emit_cancelled(self, task_id: str, session_id: str) -> None:
        if task_id in self.terminal_tasks:
            return
        with suppress(Exception):
            session = self.sessions.load(session_id)
            session.status = "cancelled"
            self.sessions.append(session, "task_cancelled", {"task_id": task_id})
        await self.emit("task.cancelled", session_id=session_id, task_id=task_id, data={"status": "cancelled"})
        await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "READY"})

    async def _emit_failure(
        self,
        task_id: str,
        session_id: str,
        provider: str,
        model: str,
        exc: Exception,
        request_sent: bool,
    ) -> None:
        safe = redact(str(exc))
        category = "provider"
        lower = safe.lower()
        event_type = "provider.failed"
        retryable = True

        if isinstance(exc, TaskStalledError):
            category, event_type, retryable = "runtime_stalled", "task.failed", True
        elif isinstance(exc, ApprovalTimeoutError):
            category, event_type, retryable = "approval_timeout", "task.failed", True
        elif isinstance(exc, BackgroundTaskError):
            category, event_type, retryable = "runtime_internal", "task.failed", True
        elif isinstance(exc, WorkspaceError):
            category, event_type, retryable = "workspace", "task.failed", False
        elif isinstance(exc, SessionError):
            category, event_type, retryable = "session", "task.failed", False
        elif isinstance(exc, ValidationError):
            category, event_type, retryable = "input", "task.failed", False
        elif isinstance(exc, ToolError):
            category, event_type, retryable = "tool", "task.failed", True
        elif "missing" in lower or "environment variable" in lower or "credential" in lower:
            category, retryable = "credential_missing", False
        elif "auth" in lower or "401" in lower or "403" in lower:
            category, retryable = "authentication", False
        elif "quota" in lower or "credit" in lower or "429" in lower:
            category = "quota"
        elif "approval" in lower or "permission" in lower:
            category, retryable = "permission", False

        with suppress(Exception):
            session = self.sessions.load(session_id)
            session.status = "failed"
            self.sessions.append(
                session,
                "task_failure",
                {"task_id": task_id, "category": category, "message": safe},
            )

        await self.emit(
            event_type,
            session_id=session_id,
            task_id=task_id,
            data={
                "provider": provider,
                "model": model,
                "category": category,
                "message": safe,
                "requestSent": request_sent,
                "retryable": retryable,
            },
        )
        await self.emit("phase.changed", session_id=session_id, task_id=task_id, data={"phase": "FAILED"})

    async def _message_cancel(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        task_id = str(params.get("taskId") or "")
        task = self.tasks.get(task_id)
        if task is None:
            return {"cancelled": False, "reason": "task not found"}
        task.cancel()
        return {"cancelled": True, "taskId": task_id}

    async def _provider_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        registry = ProviderRegistry(self.config, self.credentials)
        active = self.config.routing.default_provider
        providers: list[dict[str, Any]] = []
        for name in registry.names():
            profile = registry.profile(name)
            connected = registry.connected(name)
            last_test = self.provider_tests.get(name)
            if profile.quarantined:
                state = "quarantined"
            elif not profile.enabled:
                state = "disabled"
            elif name != "mock" and not profile.base_url:
                state = "needs_endpoint"
            elif not connected:
                state = "needs_key"
            elif last_test and last_test.get("ok"):
                state = "ready"
            elif last_test and not last_test.get("ok"):
                state = "failed"
            else:
                state = "configured"
            if name == active:
                state = "active" if state not in {"needs_endpoint", "needs_key", "failed"} else state
            providers.append(
                {
                    "id": name,
                    "displayName": registry.display_name(name),
                    "type": profile.type,
                    "connected": connected,
                    "credentialSaved": bool(self.credentials.get(name)),
                    "environment": registry.env_name(name),
                    "defaultModel": registry.default_model(name),
                    "baseUrl": profile.base_url or "",
                    "active": name == active,
                    "custom": registry.is_custom(name),
                    "state": state,
                    "enabled": profile.enabled,
                    "quarantined": profile.quarantined,
                    "quarantineReason": profile.quarantine_reason or "",
                    "lastTest": last_test or {},
                }
            )
        return {"active": active, "providers": providers}

    async def _provider_select(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        session_id = str(params.get("sessionId") or "")
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        profile = registry.profile(provider)
        if profile.quarantined:
            reason = profile.quarantine_reason or "connection test failed"
            raise RPCError(-32602, f"{provider} is quarantined: {reason}. Repair and test it before activation")
        if not profile.enabled:
            raise RPCError(-32602, f"{provider} is disabled. Restore it before activation")
        if provider != "mock" and not profile.base_url:
            raise RPCError(-32602, f"{provider} needs an API endpoint before it can be activated")
        if provider != "mock":
            test_result = await self._provider_test({"provider": provider}, _request_id)
            if not test_result.get("ok"):
                raise RPCError(-32020, f"{provider} failed its connection gate", {"detail": test_result.get("detail"), "category": test_result.get("category")})
        model = registry.default_model(provider)
        self.config.routing.default_provider = provider
        self.config.routing.default_model = model
        save_config(self.config)
        self._update_session_provider_model(session_id, provider, model)
        await self.emit("provider.selected", session_id=session_id or None, data={"provider": provider, "model": model})
        return {"provider": provider, "model": model, "connected": registry.connected(provider)}

    async def _provider_connect(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        api_key = str(params.get("apiKey") or "")
        test = bool(params.get("test", True))
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        if registry.env_name(provider) is None:
            return {"provider": provider, "saved": False, "connected": True, "message": "Provider does not require an API key."}
        try:
            self.credentials.set(provider, api_key)
            model_count: int | None = None
            if test:
                result = await self._provider_test({"provider": provider}, _request_id)
                if not result.get("ok"):
                    raise ProviderError(str(result.get("detail") or "Provider connection test failed"))
                model_count = int(result.get("modelCount") or 0)
            return {"provider": provider, "saved": True, "connected": True, "modelCount": model_count}
        except Exception:
            self.credentials.delete(provider)
            raise

    async def _provider_disconnect(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        deleted = self.credentials.delete(provider)
        self.provider_tests.pop(provider, None)
        return {"provider": provider, "deleted": deleted}

    async def _provider_settings_get(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider).strip()
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        profile = registry.profile(provider)
        return {
            "provider": provider,
            "displayName": registry.display_name(provider),
            "type": profile.type,
            "connected": registry.connected(provider),
            "credentialSaved": bool(self.credentials.get(provider)),
            "environment": registry.env_name(provider),
            "baseUrl": profile.base_url or "",
            "endpointEditable": registry.endpoint_editable(provider),
            "defaultModel": registry.default_model(provider),
            "modelsPath": profile.models_path,
            "chatPath": profile.chat_path,
            "timeoutSeconds": profile.timeout_seconds,
            "headers": dict(profile.headers),
            "organization": profile.organization or "",
            "project": profile.project or "",
            "verifySSL": profile.verify_ssl,
            "authHeader": profile.auth_header,
            "authPrefix": profile.auth_prefix,
            "active": provider == self.config.routing.default_provider,
            "custom": registry.is_custom(provider),
            "enabled": profile.enabled,
            "quarantined": profile.quarantined,
            "quarantineReason": profile.quarantine_reason or "",
            "lastTest": self.provider_tests.get(provider) or {},
        }

    async def _provider_settings_set(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        profile = registry.profile(provider)
        if provider == "mock" and any(key in params for key in {"baseUrl", "modelsPath", "chatPath"}):
            raise RPCError(-32602, "The diagnostic mock provider has no editable network endpoint")

        def optional_text(key: str, current: str | None) -> str | None:
            if key not in params:
                return current
            value = str(params.get(key) or "").strip()
            return value or None

        if "displayName" in params:
            profile.display_name = optional_text("displayName", profile.display_name)
        if "baseUrl" in params:
            endpoint = str(params.get("baseUrl") or "").strip().rstrip("/")
            if endpoint:
                parsed = urlparse(endpoint)
                if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                    raise RPCError(-32602, "Endpoint must be a complete http:// or https:// URL")
            profile.base_url = endpoint or None
        if "defaultModel" in params:
            model = str(params.get("defaultModel") or "").strip()
            if not model:
                raise RPCError(-32602, "defaultModel cannot be empty")
            profile.default_model = model
        for rpc_key, attr in (("modelsPath", "models_path"), ("chatPath", "chat_path")):
            if rpc_key in params:
                path = str(params.get(rpc_key) or "").strip()
                if not path.startswith("/") or any(ch.isspace() for ch in path):
                    raise RPCError(-32602, f"{rpc_key} must start with / and contain no spaces")
                setattr(profile, attr, path)
        if "timeoutSeconds" in params:
            try:
                timeout = int(params.get("timeoutSeconds"))
            except (TypeError, ValueError) as exc:
                raise RPCError(-32602, "timeoutSeconds must be an integer") from exc
            if not 5 <= timeout <= 600:
                raise RPCError(-32602, "timeoutSeconds must be between 5 and 600")
            profile.timeout_seconds = timeout
        if "headers" in params:
            headers = params.get("headers")
            if not isinstance(headers, dict):
                raise RPCError(-32602, "headers must be an object")
            profile.headers = {str(key): str(value) for key, value in headers.items()}
        if "organization" in params:
            profile.organization = optional_text("organization", profile.organization)
        if "project" in params:
            profile.project = optional_text("project", profile.project)
        if "verifySSL" in params:
            profile.verify_ssl = bool(params.get("verifySSL"))
        if "authHeader" in params:
            profile.auth_header = str(params.get("authHeader") or "").strip()
        if "authPrefix" in params:
            profile.auth_prefix = str(params.get("authPrefix") or "")
        if "type" in params:
            if not registry.is_custom(provider):
                raise RPCError(-32602, "Built-in provider protocol types cannot be changed")
            profile.type = str(params.get("type") or "").strip()

        # Re-run dataclass validation after applying the patch.
        try:
            profile = ProviderConfig(**profile.__dict__) if hasattr(profile, "__dict__") else ProviderConfig(**{
                field: getattr(profile, field)
                for field in (
                    "type", "display_name", "base_url", "api_key_env", "default_model",
                    "models_path", "chat_path", "timeout_seconds", "headers", "organization",
                    "project", "verify_ssl", "auth_header", "auth_prefix", "enabled",
                    "quarantined", "quarantine_reason",
                )
            })
        except (TypeError, ValueError) as exc:
            raise RPCError(-32602, str(exc)) from exc

        self.config.providers[provider] = profile
        if provider == self.config.routing.default_provider and profile.default_model:
            self.config.routing.default_model = profile.default_model
        save_config(self.config)
        self.provider_tests.pop(provider, None)
        await self.emit(
            "provider.settings.updated",
            data={
                "provider": provider,
                "baseUrl": profile.base_url or "",
                "defaultModel": profile.default_model or "",
                "modelsPath": profile.models_path,
                "chatPath": profile.chat_path,
            },
        )
        return await self._provider_settings_get({"provider": provider}, _request_id)

    async def _provider_test(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider).strip()
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        started = time.perf_counter()
        profile = registry.profile(provider)
        preflight_error = ""
        preflight_category = "configuration"
        if provider != "mock" and not profile.base_url:
            preflight_error = "API endpoint is not configured"
            preflight_category = "endpoint_missing"
        elif profile.api_key_env is not None and not (self.credentials.get(provider) or os.getenv(profile.api_key_env)):
            preflight_error = "Provider credential is not configured"
            preflight_category = "credential_missing"
        try:
            if preflight_error:
                raise ProviderError(preflight_error)
            models = await ModelCatalogue(self.config, self.credentials).list(provider)
            result = {
                "provider": provider,
                "ok": True,
                "state": "ready",
                "detail": f"Connected; {len(models)} model(s) available",
                "modelCount": len(models),
                "latencyMs": max(1, round((time.perf_counter() - started) * 1000)),
                "testedAt": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            message = redact(str(exc))
            lower = message.lower()
            category = preflight_category if preflight_error else "endpoint"
            if not preflight_error and ("credential" in lower or "authentication" in lower or "rejected" in lower):
                category = "authentication"
            elif "timeout" in lower:
                category = "timeout"
            elif "rate limit" in lower or "quota" in lower:
                category = "quota"
            result = {
                "provider": provider,
                "ok": False,
                "state": "failed",
                "category": category,
                "detail": message,
                "modelCount": 0,
                "latencyMs": max(1, round((time.perf_counter() - started) * 1000)),
                "testedAt": datetime.now(timezone.utc).isoformat(),
            }
        self.provider_tests[provider] = result
        if registry.is_custom(provider):
            profile = registry.profile(provider)
            if result.get("ok"):
                profile.enabled = True
                profile.quarantined = False
                profile.quarantine_reason = None
            elif result.get("category") not in {"credential_missing", "endpoint_missing"}:
                profile.enabled = False
                profile.quarantined = True
                profile.quarantine_reason = str(result.get("detail") or "connection test failed")[:240]
                if self.config.routing.default_provider == provider:
                    self.config.routing.default_provider = "mock"
                    self.config.routing.default_model = "nexus-mock"
            self.config.providers[provider] = profile
            save_config(self.config)
        await self.emit("provider.tested", data=result)
        return result

    async def _provider_profile_create(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        name = str(params.get("name") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,31}", name):
            raise RPCError(-32602, "Provider name must be 2-32 lowercase letters, numbers, dots, dashes, or underscores")
        registry = ProviderRegistry(self.config, self.credentials)
        if name in registry.names():
            raise RPCError(-32602, f"Provider already exists: {name}")
        provider_type = str(params.get("type") or "openai_compatible").strip()
        env_name = str(params.get("apiKeyEnv") or f"{re.sub(r'[^A-Z0-9]+', '_', name.upper())}_API_KEY").strip()
        profile = ProviderConfig(
            type=provider_type,
            display_name=str(params.get("displayName") or name.replace("-", " ").title()),
            base_url=str(params.get("baseUrl") or "").strip().rstrip("/") or None,
            api_key_env=env_name or None,
            default_model=str(params.get("defaultModel") or "configured-model").strip(),
        )
        self.config.providers[name] = profile
        save_config(self.config)
        await self.emit("provider.profile.created", data={"provider": name, "type": provider_type})
        return await self._provider_settings_get({"provider": name}, _request_id)

    async def _provider_profile_quarantine(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        reason = redact(str(params.get("reason") or "Disabled by user").strip())[:240]
        registry = ProviderRegistry(self.config, self.credentials)
        if not registry.is_custom(provider):
            raise RPCError(-32602, "Only custom provider profiles can be quarantined")
        profile = registry.profile(provider)
        profile.enabled = False
        profile.quarantined = True
        profile.quarantine_reason = reason or "Disabled by user"
        self.config.providers[provider] = profile
        if self.config.routing.default_provider == provider:
            self.config.routing.default_provider = "mock"
            self.config.routing.default_model = "nexus-mock"
        save_config(self.config)
        await self.emit("provider.profile.quarantined", data={"provider": provider, "reason": profile.quarantine_reason})
        return await self._provider_settings_get({"provider": provider}, _request_id)

    async def _provider_profile_restore(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        registry = ProviderRegistry(self.config, self.credentials)
        if not registry.is_custom(provider):
            raise RPCError(-32602, "Only custom provider profiles can be restored")
        profile = registry.profile(provider)
        profile.enabled = True
        profile.quarantined = False
        profile.quarantine_reason = None
        self.config.providers[provider] = profile
        self.provider_tests.pop(provider, None)
        save_config(self.config)
        await self.emit("provider.profile.restored", data={"provider": provider})
        return await self._provider_settings_get({"provider": provider}, _request_id)

    async def _provider_profile_delete(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or "").strip()
        registry = ProviderRegistry(self.config, self.credentials)
        if not registry.is_custom(provider):
            raise RPCError(-32602, "Only custom provider profiles can be deleted")
        if self.config.routing.default_provider == provider:
            self.config.routing.default_provider = "mock"
            self.config.routing.default_model = "nexus-mock"
        del self.config.providers[provider]
        self.credentials.delete(provider)
        self.provider_tests.pop(provider, None)
        save_config(self.config)
        await self.emit("provider.profile.deleted", data={"provider": provider})
        return {"provider": provider, "deleted": True, "active": self.config.routing.default_provider}

    async def _model_list(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider)
        try:
            rows = await ModelCatalogue(self.config, self.credentials).list(provider)
        except Exception as exc:
            raise RPCError(-32020, "Model catalogue failed", {"detail": redact(str(exc)), "provider": provider}) from exc
        return {
            "provider": provider,
            "active": self.config.routing.default_model if provider == self.config.routing.default_provider else "",
            "models": [
                {
                    "id": row.id,
                    "name": row.name,
                    "contextLength": row.context_length,
                    "description": row.description,
                    "source": row.source,
                    "capabilities": list(row.capabilities),
                }
                for row in rows
            ],
        }

    async def _model_select(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        provider = str(params.get("provider") or self.config.routing.default_provider)
        model = str(params.get("model") or "").strip()
        session_id = str(params.get("sessionId") or "")
        if not model:
            raise RPCError(-32602, "model is required")
        registry = ProviderRegistry(self.config, self.credentials)
        if provider not in registry.names():
            raise RPCError(-32602, f"Unknown provider: {provider}")
        profile = registry.profile(provider)
        profile.default_model = model
        self.config.providers[provider] = profile
        self.config.routing.default_provider = provider
        self.config.routing.default_model = model
        save_config(self.config)
        self._update_session_provider_model(session_id, provider, model)
        await self.emit("model.selected", session_id=session_id or None, data={"provider": provider, "model": model})
        return {"provider": provider, "model": model}

    def _update_session_provider_model(self, session_id: str, provider: str, model: str) -> None:
        if not session_id:
            return
        with suppress(Exception):
            session = self.sessions.load(session_id)
            session.provider = provider
            session.model = model
            self.sessions.save(session)

    async def _permissions_get(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return {
            "mode": self.config.agent.permission_mode,
            "modes": ["strict", "balanced", "autonomous"],
            "missionGate": {
                "large": "required",
                "critical": "required",
                "persistentApproval": False,
                "description": "Large missions require explicit operator authorization before provider execution.",
            },
        }

    async def _permissions_set(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        mode = str(params.get("mode") or "")
        if mode not in {"strict", "balanced", "autonomous"}:
            raise RPCError(-32602, "mode must be strict, balanced, or autonomous")
        self.config.agent.permission_mode = mode
        save_config(self.config)
        return {"mode": mode}

    async def _mission_approval_respond(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        approval_id = str(params.get("approvalId") or "").strip()
        decision = str(params.get("decision") or "").strip().lower()
        note = redact(str(params.get("note") or "").strip())[:300]
        if decision not in {"approve", "approve_strict", "deny"}:
            raise RPCError(-32602, "decision must be approve, approve_strict, or deny")
        pending = self.pending_mission_approvals.get(approval_id)
        if pending is None:
            raise RPCError(-32044, "Mission approval request is no longer active")
        if decision == "approve_strict" and not bool(pending.get("strict_available")):
            raise RPCError(-32602, "strict mission control is not available for this route")
        future = pending["future"]
        assessment = pending["assessment"]
        permission_mode = "strict" if decision == "approve_strict" else self.config.agent.permission_mode
        await self.emit(
            "mission.approval.resolved",
            session_id=str(pending["session_id"]),
            task_id=str(pending["task_id"]),
            data={
                "approvalId": approval_id,
                "decision": decision,
                "accepted": decision in {"approve", "approve_strict"},
                "permissionMode": permission_mode,
                "scale": assessment.scale.value,
                "risk": assessment.risk,
                "note": note,
            },
        )
        if not future.done():
            future.set_result(decision)
        return {
            "approvalId": approval_id,
            "decision": decision,
            "accepted": decision in {"approve", "approve_strict"},
            "permissionMode": permission_mode,
        }

    async def _permission_respond(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        approval_id = str(params.get("approvalId") or "").strip()
        decision = str(params.get("decision") or "").strip().lower()
        note = redact(str(params.get("note") or "").strip())[:300]
        if decision not in {"allow_once", "always_repo", "deny"}:
            raise RPCError(-32602, "decision must be allow_once, always_repo, or deny")
        pending = self.pending_approvals.get(approval_id)
        if pending is None:
            raise RPCError(-32043, "Approval request is no longer active")
        if decision == "always_repo":
            self.permission_grants.grant(
                self.workspace,
                str(pending["tool"]),
                str(pending["risk"]),
            )
        future = pending["future"]
        if not future.done():
            future.set_result(decision in {"allow_once", "always_repo"})
        await self.emit(
            "permission.resolved",
            session_id=str(pending["session_id"]),
            task_id=str(pending["task_id"]),
            data={
                "approvalId": approval_id,
                "tool": pending["tool"],
                "risk": pending["risk"],
                "decision": decision,
                "note": note,
            },
        )
        return {"approvalId": approval_id, "decision": decision, "accepted": True}

    async def _tool_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        _, tools, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.config.routing.default_provider,
            self.config.routing.default_model,
            credentials=self.credentials,
        )
        return {"tools": tools.descriptors()}

    async def _tool_execute(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        name = str(params.get("name") or "").strip()
        arguments = params.get("arguments") or {}
        if not name or not isinstance(arguments, dict):
            raise RPCError(-32602, "name and object arguments are required")
        _, tools, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.config.routing.default_provider,
            self.config.routing.default_model,
            credentials=self.credentials,
        )
        try:
            approved = bool(params.get("approved", False))
            result = await tools.execute(
                name,
                arguments,
                auto_approve=approved or self.config.agent.permission_mode == "autonomous",
            )
        except Exception as exc:
            raise RPCError(-32030, "Tool execution failed", {"tool": name, "detail": redact(str(exc))}) from exc
        return {"name": name, "ok": result.ok, "output": result.output, "metadata": result.metadata}


    async def _skill_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return {"skills": [manifest.to_dict() for manifest in self.skills.list()]}

    async def _skill_run(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        skill_id = str(params.get("skillId") or params.get("id") or "").strip()
        if not skill_id:
            raise RPCError(-32602, "skillId is required")
        try:
            manifest = self.skills.get(skill_id)
        except KeyError as exc:
            raise RPCError(-32602, str(exc)) from exc
        _, tools, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.config.routing.default_provider,
            self.config.routing.default_model,
            credentials=self.credentials,
        )
        approved = bool(params.get("approved", False))
        async def relay(event_type: str, data: dict[str, Any]) -> None:
            await self.emit(event_type, data=data)
        try:
            result = await SkillRunner(tools).run(
                manifest,
                auto_approve=approved or self.config.agent.permission_mode == "autonomous",
                on_event=relay,
            )
        except Exception as exc:
            raise RPCError(-32031, "Skill execution failed", {"skill": skill_id, "detail": redact(str(exc))}) from exc
        return result.to_dict()

    async def _agent_list(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return {"agents": list(AGENTS)}

    async def _fabric_status(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return mission_fabric_report()

    async def _brain_status(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return {
            "protocol": COGNITIVE_PROTOCOL,
            "mode": self.config.agent.brain_mode,
            "maxCycles": self.config.agent.max_iterations,
            "maxRepairs": self.config.agent.max_repairs,
            "noProgressLimit": self.config.agent.no_progress_limit,
            "loop": ["INTAKE", "CONTRACT", "MODEL", "DECOMPOSE", "SELECT", "CRITIC", "ACT", "OBSERVE", "VERIFY", "REFLECT", "RECOVER", "REPORT"],
            "gates": ["task contract", "registered tools", "workspace permissions", "evidence ledger", "verification", "no-progress guard"],
            "providerRole": "Proposes actions; NEXUS owns canonical state, strategy, workflow, permissions, criticism, evidence, recovery, and completion.",
            "strategyProfiles": ["fast", "standard", "deep"],
            "agents": list(AGENTS),
            "skills": [manifest.to_dict() for manifest in self.skills.list()],
        }

    async def _memory_list(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        limit = max(1, min(int(params.get("limit") or 20), 100))
        return {"records": self.memory.list(limit=limit)}

    async def _workspace_index(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        max_files = max(1, min(int(params.get("maxFiles") or 500), 5000))
        _, tools, _, _ = build_runtime(
            self.config,
            self.workspace,
            self.config.routing.default_provider,
            self.config.routing.default_model,
            credentials=self.credentials,
        )
        result = await tools.execute("repository_map", {"max_files": max_files}, auto_approve=True)
        return {"ok": result.ok, "output": result.output, "metadata": result.metadata}

    async def _diagnostics(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        registry = ProviderRegistry(self.config, self.credentials)
        return {
            "version": __version__,
            "protocolVersion": PROTOCOL_VERSION,
            "workspace": str(self.workspace),
            "python": sys.version.split()[0],
            "termux": bool(os.getenv("TERMUX_VERSION") or "/com.termux/" in sys.prefix),
            "activeTasks": len(self.tasks),
            "provider": self.config.routing.default_provider,
            "model": self.config.routing.default_model,
            "providerConnected": registry.connected(self.config.routing.default_provider),
            "permissionMode": self.config.agent.permission_mode,
            "savedCredentials": self.credentials.providers(),
            "approvalTimeoutSeconds": self.approval_timeout_seconds,
            "taskStaleSeconds": self.task_stale_seconds,
            "taskMaxSeconds": self.task_max_seconds,
        }

    async def _health_check(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        return run_health_checks(self.workspace, self.config, self.credentials, self.sessions).to_dict()

    async def _system_repair(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        result = repair_local_state(self.workspace, self.config, self.credentials, self.sessions)
        await self.emit("system.repaired", data={"status": result["status"], "actions": len(result["actions"])})
        return result

    async def _support_bundle(self, params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        include_crashes = max(0, min(int(params.get("includeCrashes") or 3), 10))
        health = run_health_checks(self.workspace, self.config, self.credentials, self.sessions)
        try:
            path = build_support_bundle(self.workspace, self.config, health, include_crashes=include_crashes)
        except Exception as exc:
            raise RPCError(-32060, "Unable to create support bundle", {"detail": redact(str(exc))}) from exc
        return {"path": str(path), "health": health.status, "privacy": "credentials, sessions, memory, source files, and command output excluded"}

    async def _shutdown(self, _params: dict[str, Any], _request_id: Any) -> dict[str, Any]:
        self._stopping = True
        await self._cancel_all()
        return {"shutdown": True}

    async def _cancel_all(self) -> None:
        for pending in list(self.pending_approvals.values()):
            future = pending.get("future")
            if future is not None and not future.done():
                future.set_result(False)
        for pending in list(self.pending_mission_approvals.values()):
            future = pending.get("future")
            if future is not None and not future.done():
                future.set_result("deny")
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


async def serve(workspace: Path | None = None) -> None:
    server = NexusCoreServer(workspace)
    await server.run()


async def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="NEXUS core JSON-RPC server")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    args = parser.parse_args()
    server = NexusCoreServer(args.workspace)
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
