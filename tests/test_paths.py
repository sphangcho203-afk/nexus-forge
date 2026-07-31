from pathlib import Path
import pytest
from nexus.utils.paths import resolve_in_workspace
from nexus.exceptions import WorkspaceError

def test_path_escape_blocked(tmp_path:Path):
    with pytest.raises(WorkspaceError): resolve_in_workspace("../outside",tmp_path)

def test_secret_blocked(tmp_path:Path):
    with pytest.raises(WorkspaceError): resolve_in_workspace(".env",tmp_path)

def test_symlink_escape_blocked(tmp_path:Path):
    outside=tmp_path.parent/"outside-nexus"; outside.mkdir(exist_ok=True)
    link=tmp_path/"link"; link.symlink_to(outside,target_is_directory=True)
    with pytest.raises(WorkspaceError): resolve_in_workspace("link/file",tmp_path)
