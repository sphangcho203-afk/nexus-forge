import asyncio, shlex
from pathlib import Path
from typing import Any
from nexus.tools.base import BaseTool, ToolResult
from nexus.permissions.risk import RiskLevel
from nexus.utils.redaction import redact

BLOCKED = ("rm -rf /","rm -rf ~","mkfs","/dev/sd","/dev/mmcblk","fork bomb",":(){")
class ShellTool(BaseTool):
    name="shell"; description="Run a command as an argument array inside the workspace"; risk=RiskLevel.SYSTEM_CHANGE; modifies_state=True
    def __init__(self, workspace: Path, timeout: int=120): self.workspace=workspace; self.timeout=timeout
    @property
    def schema(self): return {"type":"object","properties":{"command":{"oneOf":[{"type":"array","items":{"type":"string"}},{"type":"string"}]},"timeout":{"type":"integer"}},"required":["command"]}
    async def run(self, command: list[str] | str, timeout: int | None=None, **_: Any) -> ToolResult:
        args=shlex.split(command) if isinstance(command,str) else command
        joined=" ".join(args)
        if any(x in joined for x in BLOCKED): return ToolResult(False,"Blocked destructive command")
        if not args: return ToolResult(False,"Empty command")
        try:
            proc=await asyncio.create_subprocess_exec(*args,cwd=self.workspace,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            stdout,stderr=await asyncio.wait_for(proc.communicate(),timeout=timeout or self.timeout)
        except asyncio.TimeoutError:
            proc.kill(); await proc.wait(); return ToolResult(False,"Command timed out")
        except FileNotFoundError: return ToolResult(False,f"Command not found: {args[0]}")
        output=redact((stdout+stderr).decode(errors="replace"))
        return ToolResult(proc.returncode==0,output,{"exit_code":proc.returncode,"command":args})
