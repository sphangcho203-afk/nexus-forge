from __future__ import annotations

from pathlib import Path

import pytest

from nexus.exceptions import WorkspaceError
from nexus.runtime.mentions import context_block, resolve_mentions


def test_workspace_mentions_load_text_and_deduplicate(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('nexus')\n", encoding="utf-8")
    files = resolve_mentions("review @src/app.py and again @src/app.py", tmp_path)
    assert len(files) == 1
    assert files[0].path == "src/app.py"
    assert "print('nexus')" in files[0].content
    assert "@src/app.py" in context_block(files)


def test_workspace_mentions_reject_escape(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("nope", encoding="utf-8")
    with pytest.raises(WorkspaceError, match="escapes the workspace"):
        resolve_mentions("read @../outside.txt", tmp_path)


def test_workspace_mentions_skip_binary_and_limit_files(tmp_path: Path) -> None:
    (tmp_path / "binary.bin").write_bytes(b"abc\x00def")
    for index in range(7):
        (tmp_path / f"f{index}.txt").write_text(str(index), encoding="utf-8")
    mentions = " ".join(["@binary.bin"] + [f"@f{index}.txt" for index in range(7)])
    files = resolve_mentions(mentions, tmp_path, max_files=5)
    assert len(files) == 5
    assert all(item.path != "binary.bin" for item in files)
