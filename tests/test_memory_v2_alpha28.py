from nexus.memory.database import MemoryDatabase
from nexus.memory.manager import MemoryManager


def test_memory_provenance_edit_and_search(tmp_path):
    memory = MemoryManager(MemoryDatabase(tmp_path / "memory.db"))
    memory_id = memory.add(
        "The release command is python scripts/build_release.py",
        type_="procedural",
        tags=["release", "command"],
        source="mission",
        source_ref="turn_123:E01",
        confidence=0.9,
    )
    row = memory.list()[0]
    assert row["source"] == "mission"
    assert row["source_ref"] == "turn_123:E01"
    assert memory.search("release")[0]["id"] == memory_id
    assert memory.update(memory_id, confidence=1.0, tags=["release", "verified"])
    assert memory.list()[0]["confidence"] == 1.0
    assert memory.forget(memory_id)
