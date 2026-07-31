from pathlib import Path
import zipfile,pytest
from nexus.tools.archive import safe_extract

def test_zip_slip_blocked(tmp_path:Path):
    z=tmp_path/"bad.zip"
    with zipfile.ZipFile(z,"w") as f: f.writestr("../evil.txt","x")
    with pytest.raises(ValueError): safe_extract(z,tmp_path/"out")
