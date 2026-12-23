"""Cases in SQLite. A case is one JSON document; ids are random, so a link is the only key to a case."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_PATH = Path(os.environ.get("SECOND_SPARK_DB", "second_spark.db"))
KEEP_OPEN_HOURS = 48

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT UNIQUE NOT NULL,
    mode TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS closed_cases ON cases (closed_at) WHERE closed_at IS NOT NULL;
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class CaseStore:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)
        self.lock = threading.RLock()

    def create(self, mode: str, body: dict) -> dict:
        case_id = secrets.token_urlsafe(12)
        with self.lock, self._db:
            self._db.execute(
                "DELETE FROM cases WHERE closed_at IS NULL AND opened_at < ?",
                ((datetime.now(UTC) - timedelta(hours=KEEP_OPEN_HOURS)).isoformat(timespec="seconds"),),
            )
            self._db.execute(
                "INSERT INTO cases (id, mode, opened_at, body) VALUES (?, ?, ?, ?)",
                (case_id, mode, now(), json.dumps(body)),
            )
        return self.get(case_id)

    def get(self, case_id: str) -> dict | None:
        with self.lock:
            row = self._db.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return _load(row) if row else None

    def save(self, case: dict) -> None:
        with self.lock, self._db:
            self._db.execute(
                "UPDATE cases SET closed_at = ?, body = ? WHERE id = ?",
                (case["closed_at"], json.dumps(case["body"]), case["id"]),
            )

    def copy(self, case: dict) -> dict:
        """An independent copy that keeps its case number, for trying something else from the same point."""
        body = {**case["body"], "as": case["body"].get("as", case["number"])}
        made = self.create(case["mode"], body)
        made |= {"closed_at": case["closed_at"]}
        self.save(made)
        return made

    def shelf(self, limit: int = 30) -> list[dict]:
        """Closed practice cases. Real repairs are private to whoever holds their link."""
        with self.lock:
            rows = self._db.execute(
                "SELECT * FROM cases WHERE closed_at IS NOT NULL AND mode = 'practice' "
                "AND json_extract(body, '$.as') IS NULL AND json_extract(body, '$.board') NOT LIKE 'own-%' "
                "ORDER BY closed_at DESC, number DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_load(row) for row in rows]


def _load(row: sqlite3.Row) -> dict:
    return {
        "number": row["number"], "id": row["id"], "mode": row["mode"],
        "opened_at": row["opened_at"], "closed_at": row["closed_at"], "body": json.loads(row["body"]),
    }  # fmt: skip
