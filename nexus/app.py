from pathlib import Path

from nexus.auth.store import CredentialStore
from nexus.config.models import NexusConfig
from nexus.providers.registry import ProviderRegistry
from nexus.providers.router import ProviderRouter
from nexus.permissions.manager import PermissionManager
from nexus.tools.registry import ToolRegistry
from nexus.sessions.manager import SessionManager
from nexus.constants import DEFAULT_SESSION_DIR
from nexus.runtime.orchestrator import Orchestrator


def build_runtime(
    config: NexusConfig,
    workspace: Path,
    provider: str,
    model: str,
    approver=None,
    credentials: CredentialStore | None = None,
    permission_mode: str | None = None,
):
    registry = ProviderRegistry(config, credentials)
    router = ProviderRouter(registry, provider, model, config.routing.fallback)
    permissions = PermissionManager(permission_mode or config.agent.permission_mode, approver)
    tools = ToolRegistry(workspace, permissions, config.workspace.protect_secrets, config.agent.timeout_seconds)
    sessions = SessionManager(DEFAULT_SESSION_DIR)
    return router, tools, sessions, Orchestrator(
        router, tools, sessions, config.agent.max_iterations,
        config.agent.max_repairs, config.agent.no_progress_limit,
    )
