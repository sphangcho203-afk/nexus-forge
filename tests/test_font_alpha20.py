from __future__ import annotations

from pathlib import Path

from nexus import font


def test_termux_font_install_and_restore_are_reversible(tmp_path: Path) -> None:
    termux = tmp_path / ".termux"
    termux.mkdir()
    previous = termux / "font.ttf"
    previous.write_bytes(b"previous-font")

    installed = font.install(tmp_path)
    assert installed["installed"] is True
    assert installed["backupPresent"] is True
    assert previous.read_bytes() != b"previous-font"

    restored = font.restore(tmp_path)
    assert restored["installed"] is False
    assert restored["backupPresent"] is False
    assert previous.read_bytes() == b"previous-font"
