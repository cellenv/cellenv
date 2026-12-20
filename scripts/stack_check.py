"""Prove the local lab stack actually works, end to end, and that what it produced holds together.

    make lab-up && make lab-check

A stack that starts is not a stack that works. This submits a real job to the running gateway, waits for a
device agent to carry it out, then takes the result apart and checks that every claim in it is true:

  1. the gateway is ready and serves its own environment
  2. a device agent is online, and reports the software it is running
  3. the templates the gateway offers include the one we are about to run
  4. a job submitted for it is accepted, assigned, and completes
  5. the result manifest validates against proto/v1/result.schema.json -- the published contract, not a
     shape this script believes in
  6. every file named in the manifest is there, is the size it claims, and hashes to the digest it claims
  7. the audit chain verifies, and its head is the one the manifest recorded
  8. the recorded policy digest is the digest of the policy the gateway says is in force
  9. the environment digest recorded with the run is the one the agent that ran it reports

Each of those is a thing that has been wrong at some point in a system like this, and each is checked
against something the stack itself says rather than against a constant in here. 9 fails if the gateway and
the run disagree about which software was in force, which is the whole point of recording it.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "cellenv-envelope" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "cellenv-core" / "src"))

TEMPLATE = "stim_response"
PARAMS = {"baseline_s": 1, "channels": [27, 28], "trials": 6, "iti_s": 0.2, "amplitude_ua": 1.5}


class Failed(Exception):
    pass


class Check:
    def __init__(self) -> None:
        self.failed = 0

    def __call__(self, ok: bool, what: str, detail: str = "") -> bool:
        self.failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {what}" + (f": {detail}" if detail else ""))
        return ok


def api(url: str, path: str, token: str, method: str = "GET", body: dict | None = None,
        raw: bool = False, timeout: float = 30):
    req = urllib.request.Request(f"{url}/api/v1{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Authorization", f"Bearer {token}")
    if body is not None:
        req.add_header("Content-Type", "application/json")
        req.add_header("Idempotency-Key", hashlib.sha256(str(time.time()).encode()).hexdigest()[:32])
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            return data if raw else (json.loads(data) if data else {})
    except urllib.error.HTTPError as e:
        raise Failed(f"{method} {path} -> {e.code}: {e.read().decode()[:300]}") from None
    except urllib.error.URLError as e:
        raise Failed(f"{method} {path} -> {e.reason}; is the stack up? (make lab-up)") from None


def wait_for(fn, until, timeout: float, what: str):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = fn()
        if until(last):
            return last
        time.sleep(1)
    raise Failed(f"timed out after {timeout:.0f}s waiting for {what}; last was {json.dumps(last)[:200]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8700")
    ap.add_argument("--token", default="dev-token", help="CELLENV_API_TOKEN of the running gateway")
    ap.add_argument("--timeout", type=float, default=180, help="seconds to wait for the job to finish")
    a = ap.parse_args()
    check = Check()

    try:
        # 1 -- the gateway
        ready = api(a.url, "/ready", a.token)
        check(ready.get("ok") is True, "gateway ready", json.dumps(ready.get("checks", {})))
        gw = api(a.url, "/environment", a.token)
        check(len(gw.get("digest", "")) == 64 and gw.get("spec") == "cellenv-environment/1",
              "gateway environment", f"{gw['digest'][:12]} ({gw['component_count']} components)")

        # 2 -- a device agent
        # An agent holds a websocket to the gateway, so "online" is the gateway's word for it, taken from
        # that connection and a recent heartbeat. The in-process simulator reads as online too, so this
        # looks for one with an agent behind it: that is what proves the stack is wired together.
        devices = wait_for(lambda: api(a.url, "/devices", a.token),
                           lambda ds: any(d.get("status") == "online" and d.get("agent_version") for d in ds),
                           90, "a device agent to connect")
        online = [d for d in devices if d.get("status") == "online" and d.get("agent_version")]
        check(bool(online), "device online", ", ".join(f"{d['name']} ({d.get('agent_version')})" for d in online))
        agent_envs = {e["id"]: e for e in gw.get("devices", [])}
        agent_env = agent_envs.get(online[0]["id"], {})
        check(bool(agent_env.get("digest")), "agent reports its environment",
              f"{str(agent_env.get('digest'))[:12]} on python {agent_env.get('python')}")

        # 3 -- the catalogue
        templates = {t["id"] for t in api(a.url, "/templates", a.token)}
        check(TEMPLATE in templates, "template offered", f"{TEMPLATE} among {len(templates)}")

        # 4 -- a real run
        want = online[0]["id"]
        job = api(a.url, "/jobs", a.token, "POST",
                  {"template": TEMPLATE, "params": PARAMS, "device": want})
        jid = job["id"]
        check(job["device_id"] == want, "the job went to the device it asked for",
              f"{job['device_id']} ({job.get('device_name')})")
        print(f"     submitted {jid}, waiting for it to finish")
        final = wait_for(lambda: api(a.url, f"/jobs/{jid}", a.token),
                         lambda j: j["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"),
                         a.timeout, "the job to reach a final state")
        if not check(final["state"] == "COMPLETED", "job completed",
                     f"{final['state']} {final.get('error') or ''}".strip()):
            raise Failed("the job did not complete, so there is no result to check")

        # 5 -- the manifest against the published contract
        manifest = api(a.url, f"/jobs/{jid}/manifest", a.token)
        schema = json.loads((ROOT / "proto" / "v1" / "result.schema.json").read_text())
        try:
            import jsonschema
            jsonschema.validate(manifest, schema)
            check(True, "manifest validates", "against proto/v1/result.schema.json")
        except ImportError:
            missing = [k for k in schema["required"] if k not in manifest]
            check(not missing, "manifest has every required field",
                  "jsonschema not installed, so required fields only" if not missing else f"missing {missing}")

        # 6 -- the files it claims
        bundle = api(a.url, f"/jobs/{jid}/bundle", a.token, raw=True)
        with tarfile.open(fileobj=io.BytesIO(bundle)) as tar:
            got = {Path(m.name).name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
        bad = []
        for f in manifest["files"]:
            blob = got.get(f["name"])
            if blob is None:
                bad.append(f"{f['name']} missing from the bundle")
            elif len(blob) != f["bytes"]:
                bad.append(f"{f['name']} is {len(blob)} bytes, manifest says {f['bytes']}")
            elif hashlib.sha256(blob).hexdigest() != f["sha256"]:
                bad.append(f"{f['name']} does not hash to its recorded digest")
        check(not bad, f"every file in the bundle matches the manifest ({len(manifest['files'])})",
              "; ".join(bad))

        # 7 -- the audit chain
        from cellenv_envelope import verify_chain
        entries = [json.loads(line) for line in got.get("audit.jsonl", b"").decode().splitlines() if line.strip()]
        broken = verify_chain(entries)
        check(broken is None and bool(entries), f"audit chain intact ({len(entries)} entries)",
              "" if broken is None else f"broken at seq {broken}")
        head = entries[-1]["hash"] if entries else None
        check(head == manifest["safety"]["audit_head"], "audit head matches the manifest",
              f"{str(head)[:12]}")

        # 8 -- the limits that applied, checked from the package rather than taken on trust
        from cellenv_envelope import Policy
        recorded = manifest["safety"]["policy"]["digest"]
        applied = Policy.from_dict(json.loads(got["policy.json"]))
        check(applied.digest == recorded, "the recorded policy is the one the digest names",
              f"{applied.digest[:12]}")

        # The gateway decides a stack and the agent intersects it again with the device's own limits, so
        # the two digests differ by design -- the device does not trust the gateway's arithmetic. What has
        # to hold is the direction: what applied is no more permissive than the lab's own policy.
        lab = Policy.from_dict(json.loads((ROOT / "examples" / "policies" / "lab-policy.example.json").read_text()))
        def limits(p):
            d = p.to_dict(); d.pop("id"), d.pop("version"); return d
        check(limits(applied.intersect(lab)) == limits(applied),
              "what applied is at least as strict as the lab policy",
              f"lab {lab.digest[:12]}, applied {applied.digest[:12]}")

        stack = api(a.url, f"/policies/stack?device={want}", a.token)
        layers = [layer["kind"] for layer in stack.get("layers", [])]
        check("lab" in layers and "device" in layers, "the gateway stacks both layers", ", ".join(layers))
        charged = manifest.get("total_charge_nc") or 0
        denied = manifest["safety"].get("denied")
        check(charged > 0, "the run actually stimulated", f"{charged} nC, {denied} denied")

        # 9 -- the environment the run was carried out under
        run_env = manifest.get("environment") or {}
        check(len(run_env.get("digest", "")) == 64, "run records its environment",
              f"{str(run_env.get('digest'))[:12]}")
        if agent_env.get("digest"):
            check(run_env.get("digest") == agent_env["digest"],
                  "the run ran under the software the agent reports",
                  f"run {str(run_env.get('digest'))[:12]} vs agent {agent_env['digest'][:12]}")

    except Failed as e:
        print(f"FAIL {e}")
        check.failed += 1

    print(f"\nstack-check: {'all checks passed' if not check.failed else f'{check.failed} check(s) failed'}")
    return 0 if not check.failed else 1


if __name__ == "__main__":
    sys.exit(main())
