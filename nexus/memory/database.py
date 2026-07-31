from __future__ import annotations

from pathlib import Path
import sqlite3


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS memories(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    content TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    project TEXT,
    sensitivity TEXT NOT NULL DEFAULT 'normal',
    source TEXT NOT NULL DEFAULT 'operator',
    source_ref TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 1.0,
    visibility TEXT NOT NULL DEFAULT 'private',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(content, tags, content='memories', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS memory_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memory_fts(rowid,content,tags) VALUES(new.id,new.content,new.tags);
END;
CREATE TRIGGER IF NOT EXISTS memory_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memory_fts(memory_fts,rowid,content,tags) VALUES('delete',old.id,old.content,old.tags);
END;
CREATE TRIGGER IF NOT EXISTS memory_au AFTER UPDATE ON memories BEGIN
    INSERT INTO memory_fts(memory_fts,rowid,content,tags) VALUES('delete',old.id,old.content,old.tags);
    INSERT INTO memory_fts(rowid,content,tags) VALUES(new.id,new.content,new.tags);
END;
"""

_MIGRATIONS = {
    "source": "ALTER TABLE memories ADD COLUMN source TEXT NOT NULL DEFAULT 'operator'",
    "source_ref": "ALTER TABLE memories ADD COLUMN source_ref TEXT NOT NULL DEFAULT ''",
    "confidence": "ALTER TABLE memories ADD COLUMN confidence REAL NOT NULL DEFAULT 1.0",
    "visibility": "ALTER TABLE memories ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private'",
}


class MemoryDatabase:
    def __init__(self, path: Path):
        self.path = Path(path)

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.executescript(SCHEMA)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(memories)")}
        for column, statement in _MIGRATIONS.items():
            if column not in columns:
                connection.execute(statement)
        connection.commit()
        return connection
