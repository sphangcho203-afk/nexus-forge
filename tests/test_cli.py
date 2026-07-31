from typer.testing import CliRunner
from nexus.cli import app
runner=CliRunner()
def test_help(): assert runner.invoke(app,["--help"]).exit_code==0
def test_version():
    r=runner.invoke(app,["version"]); assert r.exit_code==0 and "0.5.0-alpha.33" in r.stdout


def test_launch_check_json_has_explicit_status(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    result = runner.invoke(app, ["launch-check", "--path", str(tmp_path), "--json"])
    assert result.exit_code in {0, 1}
    assert '"protocol": "NEXUS_LAUNCH_READINESS_V1"' in result.stdout
    assert '"status":' in result.stdout
