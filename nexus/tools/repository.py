from pathlib import Path
from typing import Any
from nexus.tools.base import BaseTool, ToolResult

IGNORE={".git",".nexus",".venv","venv","node_modules","__pycache__","dist","build",".pytest_cache",".mypy_cache",".ruff_cache",".tox",".idea",".vscode"}
class RepositoryMapTool(BaseTool):
    name="repository_map"; description="Create a compact map of repository files"
    def __init__(self, workspace: Path): self.workspace=workspace
    @property
    def schema(self): return {"type":"object","properties":{"max_files":{"type":"integer"}}}
    async def run(self,max_files:int=500,**_:Any)->ToolResult:
        rows=[]; ext={}
        for p in self.workspace.rglob("*"):
            if any(part in IGNORE for part in p.parts): continue
            if p.is_file():
                rel=str(p.relative_to(self.workspace)); rows.append(rel); ext[p.suffix]=ext.get(p.suffix,0)+1
                if len(rows)>=max_files: break
        return ToolResult(True,"\n".join(sorted(rows)),{"count":len(rows),"extensions":ext,"truncated":len(rows)>=max_files})
