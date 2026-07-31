from pathlib import Path

from nexus.runtime.launch_readiness import LAUNCH_READINESS_PROTOCOL, run_launch_readiness


def test_launch_readiness_reports_explicit_boundary(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    report = run_launch_readiness(tmp_path)
    payload = report.to_dict()
    assert payload["protocol"] == LAUNCH_READINESS_PROTOCOL
    assert payload["status"] in {"ready", "conditional", "blocked"}
    assert any(item["id"] == "control.evaluation" for item in payload["gates"])
    assert any(item["id"] == "device.certification" and not item["blocking"] for item in payload["gates"])
    assert "does not certify" in payload["boundary"]
