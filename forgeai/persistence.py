"""SQLite event persistence and portable run artifacts."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


class RunStore:
    def __init__(self, path: str | Path = "forgeai.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS run_events (id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def record(self, run_id: str, state: str, payload: dict):
        with self.connect() as db:
            db.execute("INSERT INTO run_events(run_id,state,created_at,payload) VALUES (?,?,?,?)", (run_id, state, datetime.now(UTC).isoformat(), json.dumps(payload, ensure_ascii=False)))

    def events(self, run_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT state,created_at,payload FROM run_events WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        return [{"state": s, "created_at": t, "payload": json.loads(p)} for s, t, p in rows]

