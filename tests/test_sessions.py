from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session

def test_session_roundtrip(tmp_path):
    mgr=SessionManager(tmp_path); s=Session(task="x",provider="mock",model="m"); mgr.append(s,"event",{"x":1})
    loaded=mgr.load(s.id); assert loaded.events[0].data["x"]==1
