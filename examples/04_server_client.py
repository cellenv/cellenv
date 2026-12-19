"""Submit to a Cellenv server: preflight, submit, wait, download. The same API the console uses.

    cellenv-server &                       # or: make start  (serves the console too)
    python examples/04_server_client.py   # CELLENV_URL / CELLENV_TOKEN override the defaults

The server's built-in simulator `sim-01` runs the job, so no hardware is needed.
"""
import os
import sys
import tempfile
from pathlib import Path

from cellenv import CellenvError, Client

c = Client(os.environ.get("CELLENV_URL", "http://127.0.0.1:8700"))
try:
    me = c.me()
except CellenvError as e:
    sys.exit(f"{e}\nstart a server first: cellenv-server")
print("connected as", me["name"], f"[{me['role']}]")

params = {"channels": [27, 28], "trials": 5, "baseline_s": 1, "amplitude_ua": 3.0}
v = c.validate("stim_response", params, device="sim-01")
for check in v["checks"]:
    print(("ok " if check["ok"] else "NO ") + f" {check['code']:<14} {check['message']}")
for code, fix in v.get("fixes", {}).items():               # one-parameter fixes the server suggests
    print(f"fix {code}: set {fix['param']} = {fix['value']}")
    params[fix["param"]] = fix["value"]

job = c.submit("stim_response", params, device="sim-01")
print("submitted", job["id"], job["state"], job.get("error") or "")
if job["state"] == "REJECTED":
    sys.exit(1)
job = c.wait(job["id"], timeout=120, poll=0.5)
print("finished ", job["state"], {k: v for k, v in (job.get("summary") or {}).items() if not isinstance(v, list)})
bundle = c.download(job["id"], Path(tempfile.mkdtemp()) / f"{job['id']}.tar.gz")
print("bundle   ", bundle, bundle.stat().st_size, "bytes")
assert job["state"] == "COMPLETED"
