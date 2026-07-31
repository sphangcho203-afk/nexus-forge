from nexus.memory.database import MemoryDatabase
from nexus.memory.manager import MemoryManager

def test_memory_roundtrip(tmp_path):
    m=MemoryManager(MemoryDatabase(tmp_path/"m.db")); id_=m.add("alpha beta",tags=["demo"])
    assert m.search("alpha")[0]["id"]==id_
    assert m.forget(id_)
