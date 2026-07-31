from pathlib import Path
from typing import Any

from nexus.tools.shell import ShellTool
from nexus.tools.base import ToolResult
from nexus.permissions.risk import RiskLevel


class GitStatusTool(ShellTool):
    name = "git_status"
    description = "Show Git status for the workspace when the workspace is a repository"
    risk = RiskLevel.READ_ONLY
    modifies_state = False

    async def run(self, **_: Any) -> ToolResult:
        probe = await super().run(["git", "rev-parse", "--show-toplevel"])
        if not probe.ok:
            return ToolResult(
                True,
                "Workspace is not a Git repository. Git status is unavailable, but all non-Git tools remain active.",
                {"repository": False, "workspace": str(self.workspace)},
            )
        result = await super().run(["git", "status", "--short", "--branch"])
        result.metadata["repository"] = True
        result.metadata["root"] = probe.output.strip()
        return result


class GitDiffTool(ShellTool):
    name = "git_diff"
    description = "Show the current Git diff when the workspace is a repository"
    risk = RiskLevel.READ_ONLY
    modifies_state = False

    async def run(self, **_: Any) -> ToolResult:
        probe = await super().run(["git", "rev-parse", "--show-toplevel"])
        if not probe.ok:
            return ToolResult(
                True,
                "Workspace is not a Git repository. There is no Git diff to display.",
                {"repository": False, "workspace": str(self.workspace)},
            )
        result = await super().run(["git", "diff", "--no-ext-diff"])
        result.metadata["repository"] = True
        result.metadata["root"] = probe.output.strip()
        if result.ok and not result.output.strip():
            result.output = "Git repository detected. No unstaged diff is present."
        return result
