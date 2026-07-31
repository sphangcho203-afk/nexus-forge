import platform, shutil, sqlite3, sys, os
from typing import Any
from nexus.tools.base import BaseTool, ToolResult

class SystemInfoTool(BaseTool):
    name="system_info"; description="Inspect the current runtime environment"
    async def run(self,**_:Any)->ToolResult:
        info={"python":sys.version.split()[0],"os":platform.system(),"release":platform.release(),"machine":platform.machine(),"termux":bool(os.getenv("TERMUX_VERSION") or "/com.termux/" in sys.prefix),"git":shutil.which("git"),"rg":shutil.which("rg"),"sqlite":sqlite3.sqlite_version}
        return ToolResult(True,"\n".join(f"{k}: {v}" for k,v in info.items()),info)
