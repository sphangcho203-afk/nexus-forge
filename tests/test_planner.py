import pytest
from nexus.runtime.planner import parse_json_object
from nexus.exceptions import ValidationError

def test_json_from_fence_like_text(): assert parse_json_object("text {\"a\":1} text")["a"]==1
def test_bad_json():
    with pytest.raises(ValidationError): parse_json_object("none")
