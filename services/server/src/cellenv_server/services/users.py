"""People and roles (design doc, 화면·컴포넌트 설계: 사용자 역할).

researcher  writes and submits experiments, reads policies
approver    (PI, ethics committee) proposes and approves policies, reads the audit log; does not submit
operator    manages devices and cultures (only operators retire a culture)
admin       everything; the bootstrap token (CELLENV_API_TOKEN) acts as admin

A policy change needs two people: the proposer cannot approve it.
"""
from __future__ import annotations

import time

from ..db import Database
from .security import hash_token, new_id, new_token

ROLES = ("researcher", "approver", "operator", "admin")

# What each role may do. The console hides what a role cannot do; the API refuses it.
PERMISSIONS = {
    "submit": {"researcher", "admin"},
    "policy.propose": {"approver", "researcher", "admin"},
    "policy.approve": {"approver", "admin"},
    "culture.manage": {"operator", "admin"},
    "device.manage": {"operator", "admin"},
    "user.manage": {"admin"},
}

LOCAL = {"id": "local", "name": "local", "role": "admin"}            # loopback without any token
BOOTSTRAP = {"id": "admin", "name": "admin", "role": "admin"}        # CELLENV_API_TOKEN


def can(user: dict, action: str) -> bool:
    return user["role"] in PERMISSIONS[action]


class Users:
    def __init__(self, db: Database):
        self.db = db

    def create(self, name: str, role: str) -> tuple[dict, str]:
        if role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        token = new_token("mosu")
        user = {"id": new_id("u"), "name": name, "role": role, "token_hash": hash_token(token),
                "created_at": time.time(), "disabled": 0}
        self.db.insert("users", user)
        return _public(user), token

    def by_token(self, token: str) -> dict | None:
        row = self.db.one("SELECT * FROM users WHERE token_hash=? AND disabled=0", (hash_token(token),))
        return _public(row) if row else None

    def list(self) -> list[dict]:
        return [_public(r) for r in self.db.all("SELECT * FROM users ORDER BY created_at")]


def _public(u: dict) -> dict:
    return {k: u[k] for k in ("id", "name", "role")}
