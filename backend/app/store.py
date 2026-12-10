import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    district TEXT NOT NULL,
    hazard TEXT NOT NULL,
    level TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    total_ms INTEGER,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_incidents_created ON incidents(created_at DESC);
"""


class IncidentStore:
    """Incident log in SQLite. Calls run in a worker thread to keep the event loop free."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _save(self, inc: dict) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO incidents VALUES (?,?,?,?,?,?,?,?,?)",
                (inc["id"], inc["created_at"], inc["district"], inc["assessment"]["hazard"], inc["level"],
                 inc["status"], inc["source"], inc.get("total_ms"), json.dumps(inc)),
            )

    def _list(self, limit: int, district: str | None, level: str | None) -> list[dict]:
        q = "SELECT doc FROM incidents WHERE 1=1"
        args: list[Any] = []
        if district:
            q += " AND district = ?"
            args.append(district)
        if level:
            q += " AND level = ?"
            args.append(level)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        with self._conn() as c:
            return [json.loads(r[0]) for r in c.execute(q, args)]

    def _get(self, incident_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT doc FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def _stats(self) -> dict:
        with self._conn() as c:
            total, avg_ms = c.execute(
                "SELECT COUNT(*), AVG(total_ms) FROM incidents WHERE status != 'processing'").fetchone()
            by_level = dict(c.execute("SELECT level, COUNT(*) FROM incidents GROUP BY level").fetchall())
            seq = c.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        return {"total": total, "avg_ms": round(avg_ms or 0), "by_level": by_level, "seq": seq}

    def _clear(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM incidents")

    async def save(self, inc: dict) -> None:
        await asyncio.to_thread(self._save, inc)

    async def list(self, limit: int = 50, district: str | None = None, level: str | None = None) -> list[dict]:
        return await asyncio.to_thread(self._list, limit, district, level)

    async def get(self, incident_id: str) -> dict | None:
        return await asyncio.to_thread(self._get, incident_id)

    async def stats(self) -> dict:
        return await asyncio.to_thread(self._stats)

    async def clear(self) -> None:
        await asyncio.to_thread(self._clear)
