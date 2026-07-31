import pytest
from nexus.permissions.manager import PermissionManager
from nexus.tools.registry import ToolRegistry

@pytest.mark.asyncio
async def test_read_write_and_list(tmp_path):
    r=ToolRegistry(tmp_path,PermissionManager("autonomous"))
    w=await r.execute("write_file",{"path":"a.txt","content":"hello"})
    assert w.ok
    x=await r.execute("read_file",{"path":"a.txt"})
    assert x.output=="hello"
    ls=await r.execute("list_directory",{})
    assert "a.txt" in ls.output

@pytest.mark.asyncio
async def test_shell_timeout(tmp_path):
    r=ToolRegistry(tmp_path,PermissionManager("autonomous"),timeout=1)
    out=await r.execute("shell",{"command":["python","-c","import time; time.sleep(2)"],"timeout":1},auto_approve=True)
    assert not out.ok and "timed out" in out.output
