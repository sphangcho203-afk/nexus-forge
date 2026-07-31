from pathlib import Path
from typing import Any
import difflib, os
from nexus.tools.base import BaseTool, ToolResult
from nexus.permissions.risk import RiskLevel
from nexus.utils.paths import resolve_in_workspace

class ReadFileTool(BaseTool):
    name="read_file"; description="Read a UTF-8 text file inside the workspace"
    def __init__(self, workspace: Path, protect_secrets: bool=True): self.workspace=workspace; self.protect_secrets=protect_secrets
    @property
    def schema(self): return {"type":"object","properties":{"path":{"type":"string"},"max_chars":{"type":"integer"}},"required":["path"]}
    async def run(self, path: str, max_chars: int=50000, **_: Any) -> ToolResult:
        p=resolve_in_workspace(path,self.workspace,protect_secrets=self.protect_secrets)
        if not p.is_file(): return ToolResult(False,f"Not a file: {path}")
        if p.stat().st_size>2_000_000: return ToolResult(False,"File exceeds 2 MB safety limit")
        try: text=p.read_text(encoding="utf-8")
        except UnicodeDecodeError: return ToolResult(False,"Binary or non-UTF-8 file")
        return ToolResult(True,text[:max_chars],{"path":str(p),"truncated":len(text)>max_chars})

class ListDirectoryTool(BaseTool):
    name="list_directory"; description="List files and directories inside the workspace"
    def __init__(self, workspace: Path, protect_secrets: bool=True): self.workspace=workspace; self.protect_secrets=protect_secrets
    @property
    def schema(self): return {"type":"object","properties":{"path":{"type":"string"}},"required":[]}
    async def run(self, path: str=".", **_: Any) -> ToolResult:
        p=resolve_in_workspace(path,self.workspace,protect_secrets=False)
        if not p.is_dir(): return ToolResult(False,f"Not a directory: {path}")
        rows=[]
        for item in sorted(p.iterdir(), key=lambda x:(not x.is_dir(),x.name.lower())):
            rows.append(("d " if item.is_dir() else "f ")+str(item.relative_to(self.workspace.resolve())))
        return ToolResult(True,"\n".join(rows[:1000]),{"count":len(rows),"truncated":len(rows)>1000})

class WriteFileTool(BaseTool):
    name="write_file"; description="Atomically create or replace a UTF-8 file in the workspace"; risk=RiskLevel.WORKSPACE_WRITE; modifies_state=True
    def __init__(self, workspace: Path, protect_secrets: bool=True): self.workspace=workspace; self.protect_secrets=protect_secrets
    @property
    def schema(self): return {"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}
    async def run(self, path: str, content: str, **_: Any) -> ToolResult:
        p=resolve_in_workspace(path,self.workspace,protect_secrets=self.protect_secrets); p.parent.mkdir(parents=True,exist_ok=True)
        old=p.read_text(encoding="utf-8") if p.exists() else ""
        diff="".join(difflib.unified_diff(old.splitlines(True),content.splitlines(True),fromfile=f"a/{path}",tofile=f"b/{path}"))
        tmp=p.with_name(p.name+".nexus.tmp"); tmp.write_text(content,encoding="utf-8"); os.replace(tmp,p)
        return ToolResult(True,diff or f"Wrote {path}",{"path":str(p),"bytes":len(content.encode())})
