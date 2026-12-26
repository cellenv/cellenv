"""Wires the services together. One Lab per process, created in the app lifespan."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.config import Settings
from ..db import Database
from .agents import AgentHub
from .audit import LabAudit
from .inventory import Inventory
from .jobs import Jobs
from .policies import Policies
from .studies import Studies
from .users import Users
from .witness import Witness

log = logging.getLogger("cellenv.lab")

LEGACY_DB_NAMES = ("mosa.db",)   # names used before the project was renamed to Cellenv


def adopt_legacy_db(db_path: Path) -> None:
    """Rename a database left by an install from before the rename, so its data is kept.
    Runs only when the current database file does not exist yet."""
    if db_path.exists():
        return
    for name in LEGACY_DB_NAMES:
        old = db_path.with_name(name)
        if old.exists():
            for suffix in ("", "-wal", "-shm"):
                src = old.with_name(old.name + suffix)
                if src.exists():
                    src.rename(db_path.with_name(db_path.name + suffix))
            log.warning("adopted legacy database %s as %s", old.name, db_path.name)
            return


class Lab:
    def __init__(self, settings: Settings, serving: bool = True):
        """`serving` is False for a one-off command, which may run beside a server and must leave its runs alone."""
        self.settings = settings
        adopt_legacy_db(settings.db_path)
        self.db = Database(settings.db_path)
        self.audit = LabAudit(self.db, settings.audit_key_bytes, settings.audit_keys,
                              Witness(settings.audit_witness) if settings.audit_witness else None)
        self.audit.begin()
        self.users = Users(self.db)
        self.policies = Policies(self.db, self.audit)
        self.inventory = Inventory(self.db, self.audit, settings.unreachable_after_s)
        self.studies = Studies(self.db, self.audit, require_approval=settings.require_approval)
        self.jobs = Jobs(settings, self.db, self.audit, self.policies, self.inventory, self.studies)
        self.agents = AgentHub(self.jobs, self.inventory, self.audit, settings.heartbeat_s,
                               gateway_key=settings.gateway_key_bytes)
        self.policies.seed(settings.policy_file, settings.lab_name)
        if settings.builtin_sim:
            self.inventory.ensure_builtin_sim()
        if serving:
            self.jobs.recover()

    def ready(self) -> dict:
        checks = {"database": self.db.ping(), "data_dir_writable": _writable(self.settings.runs_dir),
                  "lab_policy": self.policies.active("lab") is not None}
        return {"ok": all(checks.values()), "checks": checks}

    def close(self) -> None:
        self.jobs.shutdown()
        self.audit.close()
        self.db.close()


def _writable(path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".probe"
        probe.write_text("ok")
        probe.unlink()
        return True
    except OSError:
        return False
