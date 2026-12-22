"""Policy layers and their approval.

Layers, strictest wins: device limits -> lab policy -> project policy -> template envelope,
then the culture's health tier. Lab and project policies are versioned: a change is proposed,
then approved by a second person; approval fixes the digest, and the next change is a new version.
Jobs keep the policy they were submitted under (queued jobs are not re-judged by a later version).
"""
from __future__ import annotations

import json
import time

from cellenv_envelope import Layer, Policy, stack

from ..db import Database
from .audit import LabAudit
from .security import new_id
from .users import can

LAB = "lab"


def project_scope(name: str) -> str:
    return f"project:{name}"


class PolicyError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Policies:
    def __init__(self, db: Database, audit: LabAudit):
        self.db, self.audit = db, audit

    # ---------- bootstrap ----------
    def seed(self, policy_file, lab_name: str) -> None:
        if self.active(LAB) is not None:
            return
        body = json.loads(policy_file.read_text()) if policy_file else Policy(id="lab-default").to_dict()
        p = Policy.from_dict(body)
        self._insert(LAB, lab_name, p, status="approved", proposed_by="bootstrap", reason="initial policy",
                     decided_by="bootstrap", version=p.version)
        self.audit.append("policy", "record", f"{lab_name} {p.version} imported as the first lab policy",
                          policy=p.id, version=p.version, digest=p.digest)

    # ---------- reads ----------
    def active(self, scope: str) -> dict | None:
        return self.db.one("SELECT * FROM policies WHERE scope=? AND status='approved' ORDER BY created_at DESC LIMIT 1",
                           (scope,))

    def get(self, pid: str) -> dict | None:
        return self.db.one("SELECT * FROM policies WHERE id=?", (pid,))

    def _names(self, rows: list[dict]) -> list[dict]:
        names = {u["id"]: u["name"] for u in self.db.all("SELECT id, name FROM users")}
        names.update({"local": "local admin", "admin": "admin token", "bootstrap": "setup"})
        for r in rows:
            r["proposer_name"] = names.get(r["proposed_by"], r["proposed_by"])
            r["decider_name"] = names.get(r["decided_by"], r["decided_by"]) if r["decided_by"] else None
        return rows

    def list(self, scope: str | None = None) -> list[dict]:
        if scope:
            return self._names(self.db.all("SELECT * FROM policies WHERE scope=? ORDER BY created_at DESC", (scope,)))
        return self._names(self.db.all("SELECT * FROM policies ORDER BY created_at DESC"))

    def projects(self) -> list[str]:
        rows = self.db.all("SELECT DISTINCT scope FROM policies WHERE scope LIKE 'project:%' AND status='approved'")
        return sorted(r["scope"].split(":", 1)[1] for r in rows)

    def layers(self, device: dict | None, project: str | None, template=None) -> list[Layer]:
        out: list[Layer] = []
        if device is not None:
            out.append(Layer("device", f"{device['name']} defaults", device_policy(device)))
        lab = self.active(LAB)
        if lab is not None:
            out.append(Layer("lab", f"{lab['name']} {lab['version']}", Policy.from_dict(lab["body"])))
        if project:
            pr = self.active(project_scope(project))
            if pr is None:
                raise PolicyError(404, f"project {project!r} has no approved policy")
            out.append(Layer("project", f"{pr['name']} {pr['version']}", Policy.from_dict(pr["body"])))
        if template is not None:
            out.append(Layer("template", f"{template.id}@{template.version}", template.envelope))
        return out

    def stack_view(self, device: dict | None, project: str | None, template=None, health: float | None = None) -> dict:
        layers = self.layers(device, project, template)
        eff = layers[0].policy
        for layer in layers[1:]:
            eff = eff.intersect(layer.policy)
        return {"layers": [{"kind": l.kind, "name": l.name, "digest": l.policy.digest} for l in layers],
                "rows": stack(layers, health), "effective": {"digest": eff.digest, "id": eff.id}}

    def ensure(self, scope: str, name: str, body: dict, reason: str) -> dict:
        """Create an approved first version for a scope that has none (e.g. a new project or, in the hosted
        product, a new organization). Never replaces an existing policy: changes go through propose/decide."""
        cur = self.active(scope)
        if cur is not None:
            return cur
        row = self._insert(scope, name, Policy.from_dict({**body, "id": scope}), status="approved",
                           proposed_by="bootstrap", reason=reason, version="v1", decided_by="bootstrap")
        self.audit.append("policy", "record", f"{scope} v1 created: {reason}", policy=row["id"], digest=row["digest"])
        return row

    # ---------- changes ----------
    def propose(self, user: dict, scope: str, body: dict, reason: str, name: str | None = None) -> dict:
        if not can(user, "policy.propose"):
            raise PolicyError(403, "your role cannot propose policy changes")
        if scope != LAB and not scope.startswith("project:"):
            raise PolicyError(422, "scope must be 'lab' or 'project:<name>'")
        if not reason.strip():
            raise PolicyError(422, "a reason is required")
        try:
            p = Policy.from_dict(body)
        except (ValueError, TypeError) as e:
            raise PolicyError(422, f"invalid policy: {e}") from None
        current = self.active(scope)
        n = 1 + len(self.db.all("SELECT id FROM policies WHERE scope=? AND status IN ('approved','superseded')", (scope,)))
        version = f"v{n}"
        display = name or (current["name"] if current else (scope.split(":", 1)[1] if ":" in scope else "Lab"))
        row = self._insert(scope, display, p, status="pending", proposed_by=user["id"], reason=reason, version=version)
        self.audit.append("policy", "record", f"{display} {version} proposed by {user['name']}: {reason}"
                          + "".join(f" [warning: {w}]" for w in p.warnings()),
                          policy_id=row["id"], scope=scope, digest=row["digest"])
        return row

    def decide(self, user: dict, pid: str, approve: bool, note: str = "") -> dict:
        row = self.get(pid)
        if row is None:
            raise PolicyError(404, "no such policy")
        if row["status"] != "pending":
            raise PolicyError(409, f"policy is {row['status']}, not pending")
        if not can(user, "policy.approve"):
            raise PolicyError(403, "your role cannot approve policies")
        if row["proposed_by"] == user["id"]:
            raise PolicyError(403, "the proposer cannot approve their own change (two-person rule)")
        now = time.time()
        with self.db.lock:
            if approve:
                self.db.execute("UPDATE policies SET status='superseded' WHERE scope=? AND status='approved'", (row["scope"],))
            self.db.update("policies", "id", pid, status="approved" if approve else "rejected",
                           decided_by=user["id"], decision_note=note, decided_at=now)
        verb = "approved" if approve else "rejected"
        self.audit.append("policy", "pass" if approve else "deny",
                          f"{row['name']} {row['version']} {verb} by {user['name']}" + (f": {note}" if note else ""),
                          policy_id=pid, scope=row["scope"], digest=row["digest"])
        return self.get(pid)

    def diff(self, pid: str) -> dict:
        row = self.get(pid)
        if row is None:
            raise PolicyError(404, "no such policy")
        cur = self.active(row["scope"])
        before = cur["body"] if cur and cur["id"] != pid else {}
        after = row["body"]
        keys = sorted((set(before) | set(after)) - {"spec", "id", "version"})
        changes = [{"field": k, "before": before.get(k), "after": after.get(k)} for k in keys if before.get(k) != after.get(k)]
        queued = self.db.execute("SELECT COUNT(*) FROM jobs WHERE state='QUEUED'").fetchone()[0]
        row, = self._names([dict(row)])
        return {"policy": row, "against": cur, "changes": changes, "queued_jobs": queued}

    def _insert(self, scope: str, name: str, p: Policy, *, status: str, proposed_by: str, reason: str,
                version: str, decided_by: str | None = None) -> dict:
        body = p.to_dict()
        body["version"] = version
        digest = Policy.from_dict(body).digest
        row = {"id": new_id("pol"), "scope": scope, "name": name, "version": version, "body": body,
               "digest": digest, "status": status, "proposed_by": proposed_by, "reason": reason,
               "decided_by": decided_by, "decision_note": None, "created_at": time.time(),
               "decided_at": time.time() if decided_by else None}
        self.db.insert("policies", row)
        return row


def device_policy(device: dict) -> Policy:
    limits = device.get("limits")
    if limits:
        return Policy.from_dict(limits)
    return Policy(id=f"{device['kind']}-default")
