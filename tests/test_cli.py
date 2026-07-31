from typer.testing import CliRunner
from nexus.cli import app
runner=CliRunner()
def test_help(): assert runner.invoke(app,["--help"]).exit_code==0
def test_version():
    r=runner.invoke(app,["version"]); assert r.exit_code==0 and "0.5.0-alpha.25" in r.stdout
