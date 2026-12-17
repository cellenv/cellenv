"""Wires the services together. One Lab per process, created in the app lifespan."""
from __future__ import annotations

from ..core.config import Settings
from ..db import Database
from .agents import AgentHub
from .audit import LabAudit
from .inventory import Inventory
from .jobs import Jobs
from .policies import Policies
from .users import Users


class Lab:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db = Database(settings.db_path)
        self.audit = LabAudit(self.db, settings.audit_key_bytes)
        self.users = Users(self.db)
        self.policies = Policies(self.db, self.audit)
        self.inventory = Inventory(self.db, self.audit, settings.unreachable_after_s)
        self.jobs = Jobs(settings, self.db, self.audit, self.policies, self.inventory)
        self.agents = AgentHub(self.jobs, self.inventory, self.audit, settings.heartbeat_s)
        self.policies.seed(settings.policy_file, settings.lab_name)
        if settings.builtin_sim:
            self.inventory.ensure_builtin_sim()
        self.jobs.recover()

    def ready(self) -> dict:
        checks = {"database": self.db.ping(), "data_dir_writable": _writable(self.settings.runs_dir),
                  "lab_policy": self.policies.active("lab") is not None}
        return {"ok": all(checks.values()), "checks": checks}

    def close(self) -> None:
        self.jobs.shutdown()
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
