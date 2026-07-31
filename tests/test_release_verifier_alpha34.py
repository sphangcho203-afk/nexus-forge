from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_release_verifier_runs_without_site_packages() -> None:
    """The publisher must verify source contracts before installing dependencies."""
    completed = subprocess.run(
        [
            sys.executable,
            "-S",
            str(ROOT / "scripts" / "verify_release.py"),
            "--source-only",
            "--json",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr or completed.stdout
    result = json.loads(completed.stdout)
    assert result["status"] == "pass"
    assert result["checks"]["commands"] == "pass"
