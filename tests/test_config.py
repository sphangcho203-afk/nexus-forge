from pathlib import Path
from nexus.config.loader import load_config

def test_default_config_when_missing(tmp_path:Path):
    c=load_config(tmp_path/"missing.yaml")
    assert c.routing.default_provider=="mock"
    assert c.agent.max_iterations>=1
