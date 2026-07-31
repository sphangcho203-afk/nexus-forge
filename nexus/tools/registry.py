from pathlib import Path
from typing import Any
from nexus.tools.base import BaseTool, ToolResult
from nexus.tools.filesystem import ReadFileTool,ListDirectoryTool,WriteFileTool
from nexus.tools.shell import ShellTool
from nexus.tools.git import GitStatusTool,GitDiffTool
from nexus.tools.repository import RepositoryMapTool
from nexus.tools.archive import CreateZipTool
from nexus.tools.system import SystemInfoTool
from nexus.tools.http import HttpGetTool
from nexus.tools.search import WebSearchTool
from nexus.tools.defensive import (
    HashFileTool,
    SecurityAuditTool,
    BinaryInspectTool,
    DependencyInventoryTool,
    WorkspacePermissionAuditTool,
    LocalListeningPortsTool,
    ApkMetadataTool,
)
from nexus.permissions.manager import PermissionManager
from nexus.exceptions import ToolError
from nexus.runtime.checkpoints import CheckpointManager
from nexus.tools.transactions import AtomicEditTool, CheckpointCreateTool, CheckpointRestoreTool
from nexus.constants import DEFAULT_CHECKPOINT_DIR

class ToolRegistry:
    def __init__(self,workspace:Path,permissions:PermissionManager,protect_secrets:bool=True,timeout:int=120):
        self.workspace=workspace.resolve()
        self.permissions=permissions
        checkpoints = CheckpointManager(DEFAULT_CHECKPOINT_DIR, self.workspace)
        tools=[
            ReadFileTool(workspace,protect_secrets),
            ListDirectoryTool(workspace,protect_secrets),
            WriteFileTool(workspace,protect_secrets),
            AtomicEditTool(workspace, checkpoints, protect_secrets),
            CheckpointCreateTool(checkpoints),
            CheckpointRestoreTool(checkpoints),
            ShellTool(workspace,timeout),
            GitStatusTool(workspace,timeout),
            GitDiffTool(workspace,timeout),
            RepositoryMapTool(workspace),
            CreateZipTool(workspace),
            SystemInfoTool(),
            HttpGetTool(),
            WebSearchTool(),
            HashFileTool(workspace),
            SecurityAuditTool(workspace),
            BinaryInspectTool(workspace),
            DependencyInventoryTool(workspace),
            WorkspacePermissionAuditTool(workspace),
            LocalListeningPortsTool(),
            ApkMetadataTool(workspace),
        ]
        self.tools={t.name:t for t in tools}
    def descriptors(self): return [t.descriptor() for t in self.tools.values()]
    async def execute(self,name:str,arguments:dict[str,Any],*,auto_approve:bool=False)->ToolResult:
        tool=self.tools.get(name)
        if not tool: raise ToolError(f"Unknown tool: {name}")
        await self.permissions.authorize(tool.risk,f"Run {name} with {arguments}",auto_approve=auto_approve)
        try: return await tool.run(**arguments)
        except TypeError as exc: raise ToolError(f"Invalid arguments for {name}: {exc}") from exc
