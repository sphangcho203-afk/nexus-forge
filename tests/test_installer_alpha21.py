from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_posix_installer_supports_desktop_and_delegates_termux() -> None:
    text = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'NEXUS_VERSION="0.5.0-alpha.33"' in text
    assert "nexus-ui-${NEXUS_PLATFORM}-${NEXUS_ARCH}" in text
    assert 'exec "$NEXUS_SOURCE_DIR/install-termux.sh"' in text
    assert "Type ACCEPT" not in text
    assert "agreement accept --yes --source installer" not in text
    assert "First launch opens the guided NEXUS setup interface" in text


def test_windows_installer_defers_setup_and_activates_path() -> None:
    text = (ROOT / "install.ps1").read_text(encoding="utf-8")
    assert '$NexusVersion = "0.5.0-alpha.33"' in text
    assert "nexus-ui-windows-$Arch.exe" in text
    assert "Read-Host \"Type ACCEPT to continue\"" not in text
    assert "agreement accept --yes --source installer" not in text
    assert "SetEnvironmentVariable(\"Path\"" in text
    assert "First launch opens the guided NEXUS setup interface" in text
