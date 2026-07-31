import pytest
from nexus.config.models import NexusConfig
from nexus.providers.registry import ProviderRegistry
from nexus.providers.router import ProviderRouter
from nexus.permissions.manager import PermissionManager
from nexus.tools.registry import ToolRegistry
from nexus.sessions.manager import SessionManager
from nexus.runtime.orchestrator import Orchestrator

@pytest.mark.asyncio
async def test_mock_agent_executes_tool_and_finishes(tmp_path):
    cfg=NexusConfig(); router=ProviderRouter(ProviderRegistry(cfg),"mock","nexus-mock")
    orch=Orchestrator(router,ToolRegistry(tmp_path,PermissionManager("autonomous")),SessionManager(tmp_path/"sessions"),5)
    s=await orch.run("inspect", "mock","nexus-mock",auto_approve=True)
    assert s.status=="completed"
    assert any(e.type=="tool_result" for e in s.events)


@pytest.mark.asyncio
async def test_mock_architecture_task_reaches_verification_and_report(tmp_path):
    cfg = NexusConfig()
    router = ProviderRouter(ProviderRegistry(cfg), "mock", "nexus-mock")
    sessions = SessionManager(tmp_path / "sessions")
    orch = Orchestrator(
        router,
        ToolRegistry(tmp_path, PermissionManager("autonomous")),
        sessions,
        max_iterations=12,
    )
    session = await orch.run(
        "Inspect this repository, identify its architecture, and produce an evidence-backed report",
        "mock",
        "nexus-mock",
        auto_approve=True,
    )
    assert session.status == "completed"
    tool_names = [event.data.get("name") for event in session.events if event.type == "tool_result"]
    assert "list_directory" in tool_names
    assert "workspace_permissions" in tool_names
    assert any(event.type == "final" for event in session.events)
