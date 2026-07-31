from __future__ import annotations

from enum import StrEnum
from typing import Any

from nexus.memory.database import MemoryDatabase


class MemoryClass(StrEnum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    PREFERENCE = "preference"
    NOTE = "note"


class MemoryManager:
    def __init__(self, db: MemoryDatabase):
        self.db = db

    def add(
        self,
        content: str,
        type_: str = "note",
        tags: list[str] | None = None,
        project: str | None = None,
        *,
        source: str = "operator",
        source_ref: str = "",
        confidence: float = 1.0,
        visibility: str = "private",
        sensitivity: str = "normal",
    ) -> int:
        content = " ".join(str(content).split()).strip()
        if not content:
            raise ValueError("Memory content is required")
        if type_ not in {item.value for item in MemoryClass}:
            raise ValueError(f"Unsupported memory class: {type_}")
        confidence = max(0.0, min(1.0, float(confidence)))
        with self.db.connect() as connection:
            cursor = connection.execute(
                """INSERT INTO memories(type,content,tags,project,sensitivity,source,source_ref,confidence,visibility)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    type_, content, ",".join(sorted(set(tags or []))), project, sensitivity,
                    source, source_ref, confidence, visibility,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)

    def list(self, limit: int = 50, *, type_: str | None = None, project: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM memories"
        conditions: list[str] = []
        values: list[Any] = []
        if type_:
            conditions.append("type=?")
            values.append(type_)
        if project:
            conditions.append("project=?")
            values.append(project)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY id DESC LIMIT ?"
        values.append(max(1, min(int(limit), 500)))
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute(query, values)]

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute(
                """SELECT m.* FROM memory_fts f
                   JOIN memories m ON m.id=f.rowid
                   WHERE memory_fts MATCH ?
                   ORDER BY bm25(memory_fts), m.id DESC LIMIT ?""",
                (query, max(1, min(int(limit), 100))),
            )]

    def update(self, id_: int, *, content: str | None = None, tags: list[str] | None = None, confidence: float | None = None) -> bool:
        fields: list[str] = []
        values: list[Any] = []
        if content is not None:
            value = " ".join(content.split()).strip()
            if not value:
                raise ValueError("Memory content cannot be empty")
            fields.append("content=?")
            values.append(value)
        if tags is not None:
            fields.append("tags=?")
            values.append(",".join(sorted(set(tags))))
        if confidence is not None:
            fields.append("confidence=?")
            values.append(max(0.0, min(1.0, float(confidence))))
        if not fields:
            return False
        fields.append("updated_at=CURRENT_TIMESTAMP")
        values.append(int(id_))
        with self.db.connect() as connection:
            changed = connection.execute(
                f"UPDATE memories SET {', '.join(fields)} WHERE id=?", values
            ).rowcount > 0
            connection.commit()
            return changed

    def forget(self, id_: int) -> bool:
        with self.db.connect() as connection:
            changed = connection.execute("DELETE FROM memories WHERE id=?", (id_,)).rowcount > 0
            connection.commit()
            return changed
