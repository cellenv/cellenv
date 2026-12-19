"""Client for a Cellenv gateway: the lab server (cellenv-server) or the hosted service. Standard library only.

    from cellenv import Client
    c = Client("http://127.0.0.1:8700")              # or Client() after `cellenv login`
    v = c.validate("stim_response", {"channels": [27, 28], "amplitude_ua": 2.0})
    job = c.submit("stim_response", {"channels": [27, 28]}, device="sim-01")
    job = c.wait(job["id"])
    c.download(job["id"], "result.tar.gz")
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

CONFIG = Path(os.environ.get("CELLENV_CONFIG", Path.home() / ".config" / "cellenv" / "config.json"))
TERMINAL = {"COMPLETED", "FAILED", "REJECTED", "CANCELLED"}


class CellenvError(Exception):
    def __init__(self, status: int, message: str, detail: Any = None):
        super().__init__(f"{status}: {message}" if status else message)   # 0 = never reached the server
        self.status, self.message, self.detail = status, message, detail


def save_login(url: str, token: str | None) -> Path:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({"url": url.rstrip("/"), "token": token}))
    CONFIG.chmod(0o600)                      # the token is a secret
    return CONFIG


def load_login() -> dict:
    if CONFIG.exists():
        return json.loads(CONFIG.read_text())
    return {}


class Client:
    def __init__(self, url: str | None = None, token: str | None = None, timeout: float = 30):
        saved = load_login()
        self.url = (url or os.environ.get("CELLENV_URL") or saved.get("url") or "http://127.0.0.1:8700").rstrip("/")
        self.token = token or os.environ.get("CELLENV_TOKEN") or saved.get("token")
        self.timeout = timeout

    def _req(self, method: str, path: str, body: Any = None, headers: dict | None = None, raw: bool = False):
        h = {"Accept": "application/json", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url + "/api/v1" + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                payload = r.read()
        except urllib.error.HTTPError as e:
            try:
                d = json.loads(e.read()).get("detail")
            except Exception:
                d = None
            msg = d if isinstance(d, str) else (d or {}).get("message", e.reason) if isinstance(d, dict) else e.reason
            raise CellenvError(e.code, str(msg), d) from None
        except urllib.error.URLError as e:
            raise CellenvError(0, f"cannot reach {self.url}: {e.reason}") from None
        return payload if raw else json.loads(payload)

    @staticmethod
    def _q(**kw) -> str:
        kw = {k: v for k, v in kw.items() if v not in (None, "")}
        return "?" + urllib.parse.urlencode(kw) if kw else ""

    # ---- reads
    def me(self) -> dict: return self._req("GET", "/me")
    def templates(self) -> list[dict]: return self._req("GET", "/templates")
    def devices(self) -> list[dict]: return self._req("GET", "/devices")
    def cultures(self) -> list[dict]: return self._req("GET", "/cultures")
    def jobs(self, state: str | None = None, limit: int = 50) -> list[dict]: return self._req("GET", "/jobs" + self._q(state=state, limit=limit))
    def job(self, job_id: str) -> dict: return self._req("GET", f"/jobs/{job_id}")
    def results(self, job_id: str) -> dict: return self._req("GET", f"/jobs/{job_id}/results")

    # ---- experiments
    @staticmethod
    def _body(template, params, device, culture, project) -> dict:
        return {"template": template, "params": params or {}, "device": device, "culture": culture, "project": project}

    def validate(self, template: str, params: dict | None = None, device: str | None = None,
                 culture: str | None = None, project: str | None = None) -> dict:
        """Preflight: every check, the layer that set its limit, and a fix if one parameter change passes."""
        return self._req("POST", "/jobs:validate", self._body(template, params, device, culture, project))

    def submit(self, template: str, params: dict | None = None, device: str | None = None, culture: str | None = None,
               project: str | None = None, idempotency_key: str | None = None) -> dict:
        """Returns the job: QUEUED, or REJECTED with its reason. Retrying with the same key returns the same job."""
        return self._req("POST", "/jobs", self._body(template, params, device, culture, project),
                         headers={"Idempotency-Key": idempotency_key or uuid.uuid4().hex})

    def cancel(self, job_id: str, reason: str = "") -> dict:
        return self._req("POST", f"/jobs/{job_id}:cancel", {"reason": reason})

    def wait(self, job_id: str, timeout: float = 3600, poll: float = 1.0) -> dict:
        end = time.time() + timeout
        while True:
            job = self.job(job_id)
            if job["state"] in TERMINAL or time.time() > end:
                return job
            time.sleep(poll)

    def download(self, job_id: str, path: str | os.PathLike) -> Path:
        data = self._req("GET", f"/jobs/{job_id}/bundle", raw=True)
        p = Path(path)
        p.write_bytes(data)
        return p
