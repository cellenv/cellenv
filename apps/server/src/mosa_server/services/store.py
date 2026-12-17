"""Job records in SQLite (stdlib, one file under data_dir). Result files stay on disk in runs/;
the database only indexes them. Schema changes go through MIGRATIONS, applied in order on start."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

MIGRATIONS = [
    """CREATE TABLE jobs (
        id TEXT PRIMARY KEY,
        template TEXT NOT NULL,
        template_version TEXT NOT NULL,
        params TEXT NOT NULL,
        state TEXT NOT NULL,
        error TEXT,
        output_dir TEXT,
        summary TEXT,
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL
    )""",
    "CREATE INDEX jobs_state ON jobs(state)",
]


class JobStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.Lock()
        self._migrate()

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            self._db.execute(sql)
            self._db.execute(f"PRAGMA user_version={i}")

    @property
    def schema_version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def upsert(self, *, id: str, template: str, template_version: str, params: dict, state: str,
               error: str | None, output_dir: str | None, summary: dict | None) -> None:
        now = time.time()
        with self._lock:
            self._db.execute(
                """INSERT INTO jobs (id, template, template_version, params, state, error, output_dir, summary,
                                     created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET state=excluded.state, error=excluded.error,
                     output_dir=excluded.output_dir, summary=excluded.summary, updated_at=excluded.updated_at""",
                (id, template, template_version, json.dumps(params), state, error, output_dir,
                 json.dumps(summary) if summary is not None else None, now, now))

    def get(self, job_id: str) -> dict | None:
        row = self._db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return _row(row) if row else None

    def list(self, limit: int = 200) -> list[dict]:
        rows = self._db.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_row(r) for r in rows]

    def by_state(self, state: str) -> list[dict]:
        rows = self._db.execute("SELECT * FROM jobs WHERE state=? ORDER BY created_at", (state,)).fetchall()
        return [_row(r) for r in rows]

    def ping(self) -> bool:
        return self._db.execute("SELECT 1").fetchone()[0] == 1

    def close(self) -> None:
        self._db.close()


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["params"] = json.loads(d["params"])
    d["summary"] = json.loads(d["summary"]) if d["summary"] else None
    return d
