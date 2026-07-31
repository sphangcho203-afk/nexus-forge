import pytest
from nexus.runtime.loop_guard import LoopGuard
from nexus.exceptions import NexusError

def test_repetition_blocked():
    g=LoopGuard(10,2); g.check(0,"x",{}); g.check(1,"x",{})
    with pytest.raises(NexusError): g.check(2,"x",{})
