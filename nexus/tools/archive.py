from pathlib import Path
from typing import Any
import zipfile
from nexus.tools.base import BaseTool, ToolResult
from nexus.permissions.risk import RiskLevel
from nexus.utils.paths import resolve_in_workspace
from nexus.utils.hashing import sha256_file

class CreateZipTool(BaseTool):
    name="create_zip"; description="Create a ZIP archive from a workspace directory"; risk=RiskLevel.WORKSPACE_WRITE; modifies_state=True
    def __init__(self,workspace:Path): self.workspace=workspace
    @property
    def schema(self): return {"type":"object","properties":{"source":{"type":"string"},"output":{"type":"string"}},"required":["source","output"]}
    async def run(self,source:str,output:str,**_:Any)->ToolResult:
        src=resolve_in_workspace(source,self.workspace,protect_secrets=False); out=resolve_in_workspace(output,self.workspace,protect_secrets=False)
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
            for p in src.rglob("*"):
                if p.is_file() and not any(x in p.parts for x in {".git",".venv","__pycache__"}) and p.name != ".env": z.write(p,p.relative_to(src))
        return ToolResult(True,f"Created {out.name}",{"path":str(out),"sha256":sha256_file(out)})

def safe_extract(zip_path:Path,destination:Path)->None:
    destination=destination.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for member in z.infolist():
            target=(destination/member.filename).resolve()
            try: target.relative_to(destination)
            except ValueError: raise ValueError(f"Unsafe ZIP member: {member.filename}")
        z.extractall(destination)
