import importlib.util
from nexus.config.models import NexusConfig
from nexus.sessions.models import Session


def test_runtime_does_not_require_pydantic():
    assert importlib.util.find_spec("nexus") is not None
    config = NexusConfig.model_validate({"agent": {"max_iterations": 4}})
    assert config.agent.max_iterations == 4
    session = Session(task="x", provider="mock", model="m")
    assert Session.model_validate_json(session.model_dump_json()).task == "x"
