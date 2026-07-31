from __future__ import annotations

from pathlib import Path
import re


INSTALLER = Path(__file__).resolve().parents[1] / "install-termux.sh"


def test_installer_resolves_stable_base_python() -> None:
    text = INSTALLER.read_text(encoding="utf-8")
    assert "_base_executable" in text
    assert 'HOST_PYTHON=' in text
    assert '"$HOST_PYTHON" -m venv' in text


def test_commit_rewrite_does_not_use_mutated_active_python() -> None:
    text = INSTALLER.read_text(encoding="utf-8")
    commit = text.split("Committing upgrade atomically...", 1)[1]
    rewrite = re.search(
        r'OLD_PREFIX=.*?NEW_PREFIX=.*?([^\n]+)- "\$DEPENDENCY_PTH"',
        commit,
    )
    assert rewrite is not None
    assert '"$HOST_PYTHON"' in rewrite.group(0)
    assert ' OLD_PREFIX="$ACTIVE_VENV" NEW_PREFIX="$PREVIOUS_VENV" python ' not in commit


def test_installer_and_wheel_versions_match() -> None:
    text = INSTALLER.read_text(encoding="utf-8")
    assert 'VERSION="0.5.0-alpha.33"' in text
    assert "nexus_termux_agent-0.5.0a33-py3-none-any.whl" in text
    assert "Bundled Alpha.33 wheel" in text


def test_installer_defers_agreement_to_the_native_first_run_interface() -> None:
    text = INSTALLER.read_text(encoding="utf-8")
    assert "Type ACCEPT" not in text
    assert "NEXUS_ACCEPT_TERMS" not in text
    assert "agreement accept --yes --source installer" not in text
    assert "First-run setup opens inside the NEXUS interface" in text
