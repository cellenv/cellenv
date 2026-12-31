"""SQLite store for the lab server (stdlib, one file under data_dir). Result files stay on disk in
runs/; the database indexes them. Schema changes go through MIGRATIONS, applied in order on start
and never edited once released (0.1.0 released 1 and 2; 0.2.0 added 3; 0.3.0 added 4;
0.4.0 added 5; 0.5.0 added 6 and 7; 1.0.0 added 8; 1.1.0 added 9 and 10).

Tables, scoped to one lab:
users, devices, cultures, health_samples, template_holds, policies, studies, jobs, job_events, audit.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

MIGRATIONS: list[str] = [
    """
    CREATE TABLE users (
        id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, role TEXT NOT NULL,
        token_hash TEXT UNIQUE, created_at REAL NOT NULL, disabled INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE devices (
        id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, driver TEXT NOT NULL,
        token_hash TEXT UNIQUE, enabled INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,
        last_seen REAL, agent_version TEXT, limits TEXT, templates TEXT, info TEXT);
    CREATE TABLE cultures (
        id TEXT PRIMARY KEY, label TEXT NOT NULL UNIQUE, device_id TEXT NOT NULL REFERENCES devices(id),
        plated_at REAL, health REAL, status TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0,
        rest_until REAL NOT NULL DEFAULT 0, notes TEXT, created_at REAL NOT NULL);
    CREATE TABLE health_samples (
        culture_id TEXT NOT NULL REFERENCES cultures(id), ts REAL NOT NULL, health REAL NOT NULL,
        active_ratio REAL, mean_rate_hz REAL, responsiveness REAL, job_id TEXT);
    CREATE INDEX health_by_culture ON health_samples(culture_id, ts);
    CREATE TABLE policies (
        id TEXT PRIMARY KEY, scope TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL,
        body TEXT NOT NULL, digest TEXT NOT NULL, status TEXT NOT NULL,
        proposed_by TEXT, reason TEXT, decided_by TEXT, decision_note TEXT,
        created_at REAL NOT NULL, decided_at REAL);
    CREATE INDEX policies_scope ON policies(scope, status);
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY, template TEXT NOT NULL, template_version TEXT NOT NULL, params TEXT NOT NULL,
        device_id TEXT, culture_id TEXT, project TEXT, state TEXT NOT NULL, code TEXT, error TEXT,
        policy TEXT, created_by TEXT, idempotency_key TEXT UNIQUE, simulated INTEGER NOT NULL DEFAULT 0,
        estimate_s REAL, charge_nc REAL, progress TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
        lease_until REAL, output_dir TEXT, summary TEXT, manifest TEXT,
        created_at REAL NOT NULL, assigned_at REAL, acked_at REAL, started_at REAL, ended_at REAL,
        updated_at REAL NOT NULL);
    CREATE INDEX jobs_state ON jobs(state, created_at);
    CREATE INDEX jobs_culture ON jobs(culture_id, created_at);
    CREATE TABLE job_events (
        job_id TEXT NOT NULL, seq INTEGER NOT NULL, ts REAL NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
        PRIMARY KEY (job_id, seq));
    CREATE TABLE audit (
        seq INTEGER PRIMARY KEY, ts REAL NOT NULL, stage TEXT NOT NULL, job_id TEXT, culture_id TEXT,
        decision TEXT NOT NULL, code TEXT, message TEXT NOT NULL, data TEXT NOT NULL,
        prev TEXT NOT NULL, hash TEXT NOT NULL, sig TEXT);
    CREATE INDEX audit_job ON audit(job_id);
    """,
    # 2: run provenance
    """
    ALTER TABLE jobs ADD COLUMN provenance TEXT;
    """,
    # 3: what a culture is: species, cell line, cell type (cellenv.terms)
    """
    ALTER TABLE cultures ADD COLUMN description TEXT;
    """,
    # 4: which key signed an entry, so a key can be replaced
    """
    ALTER TABLE audit ADD COLUMN key_id TEXT;
    """,
    # 5: a template held on a culture after a run that left it much less active; open until released
    """
    CREATE TABLE template_holds (
        job_id TEXT PRIMARY KEY, culture_id TEXT NOT NULL REFERENCES cultures(id), template TEXT NOT NULL,
        pre_hz REAL NOT NULL, post_hz REAL NOT NULL, created_at REAL NOT NULL,
        released_at REAL, released_by TEXT, note TEXT);
    CREATE INDEX holds_by_culture ON template_holds(culture_id, released_at);
    """,
    # 6: preregistered studies and the arm a run was given
    """
    CREATE TABLE studies (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, question TEXT NOT NULL, hypothesis TEXT NOT NULL,
        template TEXT NOT NULL, template_version TEXT NOT NULL, params TEXT NOT NULL, arms TEXT NOT NULL,
        control TEXT, digest TEXT NOT NULL, status TEXT NOT NULL, notes TEXT,
        registered_by TEXT NOT NULL, registered_at REAL NOT NULL,
        closed_at REAL, closed_by TEXT, close_note TEXT);
    CREATE INDEX studies_status ON studies(status, registered_at);
    ALTER TABLE jobs ADD COLUMN study_id TEXT REFERENCES studies(id);
    ALTER TABLE jobs ADD COLUMN arm TEXT;
    CREATE INDEX jobs_study ON jobs(study_id, arm);
    """,
    # 7: the ethics approval a study runs under
    """
    ALTER TABLE studies ADD COLUMN approval TEXT;
    """,
    # 8: the spec the lab declared for a device, which a validation is measured against
    """
    ALTER TABLE devices ADD COLUMN declared TEXT;
    """,
    # 9: the film a run was submitted with, and where it sat on the array it was worked out against
    """
    ALTER TABLE jobs ADD COLUMN film TEXT;
    ALTER TABLE jobs ADD COLUMN placement TEXT;
    """,
    # 10: the film a study registered, in place of the channel numbers it used to fix
    """
    ALTER TABLE studies ADD COLUMN film TEXT;
    """,
]

JSON_COLUMNS = {"description", "provenance", "params", "film", "placement", "policy", "progress", "summary", "manifest", "limits", "templates", "info", "declared", "body", "data", "arms", "approval"}


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self.lock = threading.RLock()
        self._migrate()

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(f"database schema v{version} is newer than this server (v{len(MIGRATIONS)})")
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            self._db.executescript(f"BEGIN; {sql}; PRAGMA user_version={i}; COMMIT;")

    @property
    def schema_version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    # ---- tiny query helpers; every value that is a dict/list is stored as JSON ----
    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            return self._db.execute(sql, args)

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        with self.lock:
            row = self._db.execute(sql, args).fetchone()
        return _decode(row) if row else None

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            rows = self._db.execute(sql, args).fetchall()
        return [_decode(r) for r in rows]

    def insert(self, table: str, row: dict[str, Any]) -> None:
        cols = list(row)
        self.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                     tuple(_encode(row[c]) for c in cols))

    def update(self, table: str, key: str, key_value: Any, **values: Any) -> None:
        if table == "jobs":
            values.setdefault("updated_at", time.time())
        sets = ",".join(f"{c}=?" for c in values)
        self.execute(f"UPDATE {table} SET {sets} WHERE {key}=?", tuple(_encode(v) for v in values.values()) + (key_value,))

    def ping(self) -> bool:
        return self.execute("SELECT 1").fetchone()[0] == 1

    def close(self) -> None:
        self._db.close()


def _encode(v: Any) -> Any:
    return json.dumps(v) if isinstance(v, (dict, list)) else v


def _decode(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k in JSON_COLUMNS & d.keys():
        if isinstance(d[k], str):
            d[k] = json.loads(d[k])
    return d
