from __future__ import annotations

from pathlib import Path
import asyncio
import json
import os
import platform
import shutil
import subprocess
import sqlite3
import sys

import typer
from rich.table import Table

from nexus import __version__
from nexus.agents import AGENTS
from nexus.app import build_runtime
from nexus.auth.store import CredentialStore
from nexus.bridges.manager import AgentBridgeManager
from nexus.bridges.store import BridgeSessionStore
from nexus.config.loader import ensure_default_config, load_config, save_config
from nexus.constants import DEFAULT_AUTH_PATH, DEFAULT_BRIDGE_SESSION_PATH, DEFAULT_CONFIG_PATH, DEFAULT_DB_PATH, DEFAULT_SESSION_DIR
from nexus.components import component_report
from nexus.exceptions import NexusError
from nexus import font as nexus_font
from nexus.memory.database import MemoryDatabase
from nexus.memory.manager import MemoryManager
from nexus.providers.base import Message
from nexus.providers.catalogue import ModelCatalogue
from nexus.providers.registry import ProviderRegistry
from nexus.runtime.planner import Planner
from nexus.runtime.intelligence import analyse_task
from nexus.permissions.mission_approval import assess_mission
from nexus.runtime.health import repair_local_state, run_health_checks
from nexus.runtime.evaluation import run_evaluation
from nexus.runtime.launch_readiness import run_launch_readiness
from nexus.runtime.fabric import mission_fabric_report
from nexus.runtime.support import build_support_bundle
from nexus.sessions.manager import SessionManager
from nexus.setup import (
    CURRENT_AGREEMENT_VERSION,
    accept_agreement,
    agreement_lines,
    load_setup_state,
    run_setup as run_first_setup,
    setup_complete,
)
from nexus.tui import run_tui
from nexus.ui.console import NexusConsole
from nexus.utils.redaction import redact

app = typer.Typer(help="NEXUS: full-screen and headless terminal AI agent", no_args_is_help=True)
memory_app = typer.Typer(help="Manage persistent memory")
bridge_app = typer.Typer(help="Detect, select, and authenticate supported coding-agent CLIs")
font_app = typer.Typer(help="Install or restore the optional NEXUS Termux font")
agreement_app = typer.Typer(help="Inspect or record the pre-interface operator agreement")
auth_app = typer.Typer(help="Authorize official coding-agent accounts through their own browser flow")
app.add_typer(memory_app, name="memory")
app.add_typer(bridge_app, name="bridge")
app.add_typer(font_app, name="font")
app.add_typer(agreement_app, name="agreement")
app.add_typer(auth_app, name="auth")


def ctx_console(plain: bool = False, no_animation: bool = False):
    return NexusConsole(plain=plain, no_animation=no_animation)


def choose(config, provider, model):
    return provider or config.routing.default_provider, model or config.routing.default_model


def approver(text: str) -> bool:
    return typer.confirm(text, default=False)


@app.callback()
def main(version: bool = typer.Option(False, "--version", help="Show version and exit")):
    if version:
        typer.echo(__version__)
        raise typer.Exit()


@app.command("setup")
def setup_command(
    accept_terms: bool = typer.Option(
        False,
        "--accept-terms",
        help="Explicitly accept the current agreement without the interactive prompt",
    ),
):
    """Run the branded pre-interface setup flow."""
    if setup_complete():
        typer.echo("NEXUS setup is already complete.")
        return
    if not run_first_setup(accept_terms=accept_terms, source="cli"):
        raise typer.Exit(64)


@agreement_app.command("show")
def agreement_show():
    typer.echo(f"NEXUS operator agreement {CURRENT_AGREEMENT_VERSION}")
    for line in agreement_lines():
        typer.echo(f"- {line}")


@agreement_app.command("status")
def agreement_status(json_output: bool = typer.Option(False, "--json")):
    state = load_setup_state()
    payload = state.to_dict() | {"current": setup_complete()}
    if json_output:
        typer.echo(json.dumps(payload, indent=2))
        return
    typer.echo(f"Agreement: {'accepted' if payload['current'] else 'required'}")
    typer.echo(f"Version: {state.agreement_version or 'none'}")
    if state.accepted_at:
        typer.echo(f"Accepted: {state.accepted_at}")


@agreement_app.command("accept")
def agreement_accept(
    yes: bool = typer.Option(False, "--yes", help="Confirm acceptance"),
    source: str = typer.Option("cli", "--source", hidden=True),
):
    if not yes:
        agreement_show()
        if not typer.confirm("Accept this operator agreement?", default=False):
            raise typer.Exit(64)
    accept_agreement(source=source)
    typer.echo("NEXUS operator agreement accepted.")


@app.command("tui")
def tui(path: Path = typer.Option(Path.cwd(), "--path", help="Workspace to open")):
    """Launch the full-screen NEXUS interface."""
    run_tui(path)


@app.command()
def init(path: Path = typer.Option(Path.cwd(), "--path")):
    cfg = ensure_default_config()
    project = path / ".nexus"
    project.mkdir(exist_ok=True)
    (project / "project.json").write_text(
        json.dumps({"name": path.name, "root": str(path.resolve())}, indent=2),
        encoding="utf-8",
    )
    typer.echo(f"Config: {cfg}\nProject: {project}\nCredentials: {DEFAULT_AUTH_PATH}")


@app.command()
def chat(provider: str | None = None, model: str | None = None, plain: bool = False):
    """Headless interactive chat. Plain `nexus` launches the full-screen app."""
    config = load_config()
    credentials = CredentialStore()
    provider, model = choose(config, provider, model)
    console = ctx_console(plain)
    router, _, _, _ = build_runtime(config, Path.cwd(), provider, model, approver, credentials)
    console.banner(__version__, provider, model, str(Path.cwd()))

    async def loop():
        history = [Message("system", "You are NEXUS, a concise terminal assistant.")]
        while True:
            try:
                text = typer.prompt("you")
            except (EOFError, KeyboardInterrupt):
                break
            if text.strip() in {"/exit", "/quit"}:
                break
            history.append(Message("user", text))
            chunks = []
            async for chunk in router.stream(history):
                chunks.append(chunk)
                console.console.print(chunk, end="")
            console.console.print()
            history.append(Message("assistant", "".join(chunks)))

    try:
        asyncio.run(loop())
    except NexusError as exc:
        console.error(redact(str(exc)))
        raise typer.Exit(1)


@app.command("run")
def run_task(
    task: str,
    provider: str | None = None,
    model: str | None = None,
    auto_approve: bool = False,
    plain: bool = False,
    no_animation: bool = False,
    json_output: bool = typer.Option(False, "--json"),
):
    config = load_config()
    credentials = CredentialStore()
    provider, model = choose(config, provider, model)
    console = ctx_console(plain, no_animation)
    profile = analyse_task(task, ceiling=max(config.agent.max_iterations, 18))
    mission_scope = assess_mission(task, profile)
    if mission_scope.requires_approval and not auto_approve:
        if json_output or not sys.stdin.isatty():
            typer.echo(json.dumps({
                "status": "approval_required",
                "scale": mission_scope.scale.value,
                "risk": mission_scope.risk,
                "changeSurface": mission_scope.change_surface,
                "message": "Large missions require explicit approval. Re-run interactively or pass --auto-approve.",
            }), err=not json_output)
            raise typer.Exit(64)
        typer.echo(f"Mission checkpoint: {mission_scope.scale.value.upper()} · {mission_scope.risk.upper()} risk")
        typer.echo(f"Change surface: {mission_scope.change_surface}")
        for reason in mission_scope.reasons:
            typer.echo(f"- {reason}")
        if not typer.confirm("Approve this mission?", default=False):
            typer.echo("Mission denied before provider execution.")
            raise typer.Exit(64)
    _, _, _, orchestrator = build_runtime(config, Path.cwd(), provider, model, approver, credentials)
    if not json_output:
        console.banner(__version__, provider, model, str(Path.cwd()))

    async def go():
        return await orchestrator.run(task, provider, model, auto_approve, on_status=None if json_output else console.info)

    try:
        session = asyncio.run(go())
        final = next((e.data.get("content") for e in reversed(session.events) if e.type == "final"), "")
        if json_output:
            typer.echo(json.dumps({"session": session.id, "status": session.status, "final": final}))
        else:
            console.success(f"Session {session.id} completed")
            console.markdown(final)
    except NexusError as exc:
        console.error(redact(str(exc)))
        raise typer.Exit(1)


@app.command()
def plan(task: str, provider: str | None = None, model: str | None = None, json_output: bool = typer.Option(False, "--json")):
    config = load_config()
    credentials = CredentialStore()
    provider, model = choose(config, provider, model)
    router, _, _, _ = build_runtime(config, Path.cwd(), provider, model, approver, credentials)
    try:
        result = asyncio.run(Planner(router).plan(task))
        typer.echo(json.dumps(result, indent=None if json_output else 2))
    except NexusError as exc:
        typer.echo(redact(str(exc)), err=True)
        raise typer.Exit(1)


@app.command()
def doctor(json_output: bool = typer.Option(False, "--json"), provider: str | None = None):
    config = load_config()
    credentials = CredentialStore()
    registry = ProviderRegistry(config, credentials)
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "status": "pass" if ok else "warning", "detail": str(detail)})

    add("python", sys.version_info >= (3, 11), sys.version.split()[0])
    add("os", True, platform.platform())
    add("termux", bool(os.getenv("TERMUX_VERSION") or "/com.termux/" in sys.prefix), "detected" if os.getenv("TERMUX_VERSION") else "not detected in this environment")
    add("config", True, DEFAULT_CONFIG_PATH)
    add("credential_store", True, f"{DEFAULT_AUTH_PATH} exists={DEFAULT_AUTH_PATH.exists()}")
    add("sqlite_fts5", True, sqlite3.sqlite_version)
    add("git", bool(shutil.which("git")), shutil.which("git") or "not installed")
    add("ripgrep", bool(shutil.which("rg")), shutil.which("rg") or "optional; Python fallback used")
    add("workspace_write", os.access(Path.cwd(), os.W_OK), Path.cwd())
    if provider:
        add(f"provider:{provider}", registry.connected(provider), "saved credential or environment present" if registry.connected(provider) else "credential missing; launch nexus and use /connect")
    if json_output:
        typer.echo(json.dumps(checks, indent=2))
    else:
        table = Table("Check", "Status", "Detail")
        for check in checks:
            table.add_row(check["name"], check["status"], check["detail"])
        NexusConsole().console.print(table)
    if any(c["name"] in {"python", "config", "workspace_write"} and c["status"] != "pass" for c in checks):
        raise typer.Exit(1)


@app.command("components")
def components_command(json_output: bool = typer.Option(False, "--json")):
    """Verify that the Python core and native interface are one release."""
    report = component_report()
    if json_output:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        table = Table("Component", "Version", "Source", "Status")
        table.add_row("Python core", report.core_version, sys.executable, "verified")
        table.add_row("Protocol", report.protocol_version, report.component_contract, "verified")
        for item in report.native_candidates:
            if not item.exists:
                continue
            status = "verified" if item.matches_core else "MISMATCH"
            table.add_row("Native UI", item.version or "unknown", f"{item.source}: {item.path}", status)
        NexusConsole().console.print(table)
        typer.echo(f"Component integrity: {report.status}")
        if report.status == "mismatch":
            typer.echo("Reinstall one complete NEXUS release archive; mixed components are intentionally blocked.")
    if report.status == "mismatch":
        raise typer.Exit(1)


@app.command("health")
def health_command(json_output: bool = typer.Option(False, "--json")):
    config = load_config()
    report = run_health_checks(Path.cwd(), config, CredentialStore(), SessionManager(DEFAULT_SESSION_DIR))
    if json_output:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        table = Table("Check", "Status", "Detail", "Repair")
        for check in report.checks:
            table.add_row(check.label, check.status, check.detail, check.repair or "")
        NexusConsole().console.print(table)
        typer.echo(f"Overall health: {report.status}")
    if report.status == "fail":
        raise typer.Exit(1)


@app.command("repair")
def repair_command(json_output: bool = typer.Option(False, "--json")):
    config = load_config()
    result = repair_local_state(Path.cwd(), config, CredentialStore(), SessionManager(DEFAULT_SESSION_DIR))
    if json_output:
        typer.echo(json.dumps(result, indent=2))
    else:
        for action in result["actions"]:
            typer.echo(f"{action['status']:12} {action['action']:20} {action['path']}")
        typer.echo(f"Health after repair: {result['status']}")
    if result["status"] == "fail":
        raise typer.Exit(1)


@app.command("support")
def support_command():
    config = load_config()
    report = run_health_checks(Path.cwd(), config, CredentialStore(), SessionManager(DEFAULT_SESSION_DIR))
    path = build_support_bundle(Path.cwd(), config, report)
    typer.echo(path)
    typer.echo("Bundle excludes credentials, session contents, memory records, source files, and command output.")


@app.command()
def providers():
    config = load_config()
    registry = ProviderRegistry(config, CredentialStore())
    table = Table("Provider", "Connection", "Active model")
    for name in registry.names():
        table.add_row(name, "connected" if registry.connected(name) else "not connected", registry.default_model(name))
    NexusConsole().console.print(table)


@app.command()
def models(provider: str | None = None, json_output: bool = typer.Option(False, "--json")):
    config = load_config()
    provider = provider or config.routing.default_provider
    catalogue = ModelCatalogue(config, CredentialStore())
    try:
        results = asyncio.run(catalogue.list(provider))
    except NexusError as exc:
        typer.echo(redact(str(exc)), err=True)
        raise typer.Exit(1)
    if json_output:
        typer.echo(json.dumps([{"id": x.id, "name": x.name, "context_length": x.context_length} for x in results], indent=2))
    else:
        table = Table("Model", "Name", "Context")
        for item in results:
            table.add_row(item.id, item.name, f"{item.context_length:,}" if item.context_length else "unknown")
        NexusConsole().console.print(table)


@app.command()
def tools():
    config = load_config()
    _, registry, _, _ = build_runtime(config, Path.cwd(), "mock", "nexus-mock", approver, CredentialStore())
    table = Table("Tool", "Risk", "Description")
    for descriptor in registry.descriptors():
        table.add_row(descriptor["name"], descriptor["risk"], descriptor["description"])
    NexusConsole().console.print(table)


@app.command()
def agents():
    for name, description in AGENTS.items():
        typer.echo(f"{name:14} {description}")


@app.command()
def brain(json_output: bool = typer.Option(False, "--json")):
    """Inspect the provider-independent cognitive core and loop policy."""
    config = load_config()
    payload = {
        "protocol": "NEXUS_COGNITIVE_KERNEL_V4",
        "mode": config.agent.brain_mode,
        "maxCycles": config.agent.max_iterations,
        "maxRepairs": config.agent.max_repairs,
        "noProgressLimit": config.agent.no_progress_limit,
        "loop": ["INTAKE", "CONTRACT", "MODEL", "DECOMPOSE", "SELECT", "CRITIC", "ACT", "OBSERVE", "VERIFY", "REFLECT", "RECOVER", "REPORT"],
        "gates": ["task contract", "registered tools", "workspace permissions", "evidence ledger", "independent verification", "no-progress detection"],
        "providerRole": "Propose actions; NEXUS owns canonical state, strategy, workflow, permissions, criticism, evidence, recovery, and completion.",
    }
    if json_output:
        typer.echo(json.dumps(payload, indent=2))
        return
    typer.echo("NEXUS COGNITIVE KERNEL V4")
    typer.echo(f"Mode: {payload['mode']} · cycles: {payload['maxCycles']} · repairs: {payload['maxRepairs']}")
    typer.echo("Loop: " + " > ".join(payload["loop"]))
    typer.echo("Provider: " + payload["providerRole"])
    typer.echo("Gates: " + ", ".join(payload["gates"]))


@app.command()
def fabric(json_output: bool = typer.Option(False, "--json")):
    """Inspect the governed mission fabric: budgets, teams, providers, and skills."""
    payload = mission_fabric_report()
    if json_output:
        typer.echo(json.dumps(payload, indent=2))
        return
    typer.echo("NEXUS MISSION FABRIC")
    typer.echo(f"Protocol: {payload['protocol']} · version: {payload['version']}")
    typer.echo("Principles:")
    for item in payload["principles"]:
        typer.echo(f"- {item}")
    typer.echo("Profiles:")
    for name, row in payload["missionProfiles"].items():
        limits = row["budget"]
        typer.echo(
            f"- {name:8} cycles={limits['cycles']} tools={limits['tool_calls']} "
            f"writes={limits['workspace_writes']} network={limits['network_calls']}"
        )
    typer.echo(f"Agents: {len(payload['agents'])} · skills: {len(payload['skills'])}")
    typer.echo("Provider mesh: circuit-broken fallback with typed recovery states")


@app.command()
def evaluate(json_output: bool = typer.Option(False, "--json")):
    """Run deterministic control-plane benchmarks without provider usage."""
    report = run_evaluation()
    if json_output:
        typer.echo(report.to_json())
    else:
        table = Table("Benchmark", "Status", "Detail")
        for item in report.results:
            table.add_row(item.id, "pass" if item.passed else "fail", item.detail)
        NexusConsole().console.print(table)
        typer.echo(f"Control score: {report.passed}/{len(report.results)} ({report.score:.0%})")
        typer.echo("Boundary: this validates NEXUS control logic, not external model intelligence.")
    if report.failed:
        raise typer.Exit(1)


@app.command("launch-check")
def launch_check(
    path: Path = typer.Option(Path.cwd(), "--path", help="Workspace to validate"),
    json_output: bool = typer.Option(False, "--json"),
):
    """Run the installed-runtime release gates and print honest launch blockers."""
    report = run_launch_readiness(path)
    if json_output:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        table = Table("Gate", "Status", "Detail", "Action")
        for gate in report.gates:
            table.add_row(gate.label, gate.status, gate.detail, gate.action)
        NexusConsole().console.print(table)
        typer.echo(f"Launch status: {report.status.upper()} · score {report.score:.0%}")
        typer.echo("Boundary: third-party providers and untested physical devices are not silently certified.")
    if report.blocked:
        raise typer.Exit(1)


@app.command()
def sessions():
    for session in SessionManager(DEFAULT_SESSION_DIR).list():
        typer.echo(f"{session.id}  {session.status:10} {session.provider}:{session.model}  {session.task[:70]}")


@app.command()
def resume(session_id: str):
    session = SessionManager(DEFAULT_SESSION_DIR).load(session_id)
    typer.echo(session.model_dump_json(indent=2))


@app.command()
def config(show: bool = typer.Option(False, "--show")):
    ensure_default_config()
    typer.echo(DEFAULT_CONFIG_PATH)
    if show:
        typer.echo(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))


@app.command()
def index(path: Path = Path.cwd()):
    config = load_config()
    _, tools_registry, _, _ = build_runtime(config, path, "mock", "nexus-mock", approver, CredentialStore())
    result = asyncio.run(tools_registry.execute("repository_map", {}, auto_approve=True))
    typer.echo(result.output)
    typer.echo(json.dumps(result.metadata))


@app.command()
def version():
    typer.echo(__version__)


@app.command()
def update():
    typer.echo("Self-update is intentionally not automatic. Install a verified release after reviewing its source.")


@font_app.command("status")
def font_status(json_output: bool = typer.Option(False, "--json")):
    """Show whether the bundled Termux font is active."""
    result = nexus_font.status()
    if json_output:
        typer.echo(json.dumps(result, indent=2))
        return
    typer.echo(f"Font: {result['font']}")
    typer.echo(f"Path: {result['path']}")
    typer.echo(f"Active: {'yes' if result['installed'] else 'no'}")
    typer.echo(f"Backup: {'yes' if result['backupPresent'] else 'no'}")


@font_app.command("install")
def font_install():
    """Explicitly install JetBrains Mono for Termux, preserving the old font."""
    result = nexus_font.install()
    typer.echo(f"Installed {result['font']} at {result['path']}")
    typer.echo("Any previous custom font was preserved as font.ttf.nexus-backup.")


@font_app.command("restore")
def font_restore():
    """Restore the custom Termux font that existed before NEXUS."""
    try:
        result = nexus_font.restore()
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    typer.echo(f"Restored the previous Termux font at {result['path']}")


def bridge_manager() -> AgentBridgeManager:
    config = load_config()
    return AgentBridgeManager(
        Path.cwd(),
        BridgeSessionStore(DEFAULT_BRIDGE_SESSION_PATH),
        timeout_seconds=config.bridges.timeout_seconds,
    )


def run_official_bridge_action(agent: str, action: str) -> None:
    descriptor = asyncio.run(bridge_manager().action(agent, action))
    if descriptor.mode in {"missing", "unsupported", "notice"}:
        typer.echo(descriptor.detail or descriptor.label)
        if descriptor.mode != "notice":
            raise typer.Exit(1)
        return
    if descriptor.mode == "web":
        typer.echo(descriptor.url)
        typer.echo(descriptor.detail)
        return
    if not descriptor.argv:
        typer.echo("The official CLI did not expose that action.", err=True)
        raise typer.Exit(1)
    typer.echo(f"Leaving NEXUS controls to {descriptor.label}. Credentials remain owned by the official CLI.")
    completed = subprocess.run(
        list(descriptor.argv),
        cwd=descriptor.cwd or None,
        env=os.environ.copy(),
        check=False,
    )
    if completed.returncode != 0:
        raise typer.Exit(completed.returncode)


@auth_app.command("status")
def auth_status(json_output: bool = typer.Option(False, "--json")):
    """Show official Codex and Claude account readiness."""
    states = asyncio.run(bridge_manager().list_states())
    states = [state for state in states if state.id in {"codex", "claude"}]
    if json_output:
        typer.echo(json.dumps({"accounts": [state.to_dict() for state in states]}, indent=2))
        return
    table = Table("Account engine", "Install", "Authorization", "Version")
    for state in states:
        table.add_row(
            state.name,
            "installed" if state.installed else "missing",
            state.auth,
            state.version or "",
        )
    NexusConsole().console.print(table)


@auth_app.command("login")
def auth_login(
    agent: str,
    device_code: bool = typer.Option(
        False,
        "--device-code",
        help="Use Codex device-code authorization on a phone, remote shell, or headless terminal",
    ),
):
    """Launch an official CLI-owned browser authorization flow."""
    agent = agent.strip().lower()
    if agent not in {"codex", "claude"}:
        typer.echo("Account login currently supports `codex` and `claude`.", err=True)
        raise typer.Exit(2)
    if device_code and agent != "codex":
        typer.echo("--device-code is currently supported by the official Codex CLI only.", err=True)
        raise typer.Exit(2)
    run_official_bridge_action(agent, "login-device" if device_code else "login")


@auth_app.command("logout")
def auth_logout(agent: str):
    """Run the selected official CLI logout flow."""
    run_official_bridge_action(agent.strip().lower(), "logout")


@bridge_app.command("list")
def bridge_list(json_output: bool = typer.Option(False, "--json")):
    config = load_config()
    states = asyncio.run(bridge_manager().list_states(config.bridges.active))
    if json_output:
        typer.echo(json.dumps({"active": config.bridges.active, "bridges": [state.to_dict() for state in states]}, indent=2))
        return
    table = Table("Agent", "Install", "Account", "Version", "Active")
    for state in states:
        install = "handoff" if state.handoff_only else ("installed" if state.installed else "missing")
        table.add_row(state.name, install, state.auth, state.version or "", "yes" if state.active else "")
    NexusConsole().console.print(table)


@bridge_app.command("use")
def bridge_use(agent: str):
    agent = agent.strip().lower()
    state = asyncio.run(bridge_manager().state(agent))
    if state.handoff_only:
        typer.echo(f"{state.name} is an official web handoff, not a selectable local agent.", err=True)
        raise typer.Exit(1)
    if agent != "native" and not state.installed:
        typer.echo(state.detail, err=True)
        raise typer.Exit(1)
    config = load_config()
    config.bridges.active = agent
    save_config(config)
    typer.echo(f"Preferred agent: {state.name}")


@bridge_app.command("login")
def bridge_login(agent: str):
    run_official_bridge_action(agent, "login")


@bridge_app.command("open")
def bridge_open(agent: str):
    run_official_bridge_action(agent, "open")


@bridge_app.command("update")
def bridge_update(agent: str):
    run_official_bridge_action(agent, "update")


@bridge_app.command("logout")
def bridge_logout(agent: str):
    run_official_bridge_action(agent, "logout")


@memory_app.command("add")
def memory_add(content: str, tags: str = ""):
    identifier = MemoryManager(MemoryDatabase(DEFAULT_DB_PATH)).add(content, tags=[x for x in tags.split(",") if x])
    typer.echo(identifier)


@memory_app.command("list")
def memory_list(limit: int = 50):
    for record in MemoryManager(MemoryDatabase(DEFAULT_DB_PATH)).list(limit):
        typer.echo(f"{record['id']} [{record['type']}] {record['content']} ({record['tags']})")


@memory_app.command("search")
def memory_search(query: str):
    for record in MemoryManager(MemoryDatabase(DEFAULT_DB_PATH)).search(query):
        typer.echo(f"{record['id']} {record['content']}")


@memory_app.command("forget")
def memory_forget(id_: int):
    typer.echo("forgotten" if MemoryManager(MemoryDatabase(DEFAULT_DB_PATH)).forget(id_) else "not found")
