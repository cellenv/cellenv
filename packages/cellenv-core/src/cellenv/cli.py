"""cellenv: run templates locally, or talk to a Cellenv server.

Local:   cellenv run stim_response -p '{"channels":[27,28]}' --backend sim
Server:  cellenv login http://127.0.0.1:8700 [--token ...]
         cellenv check stim_response -p '{"amplitude_ua": 3}'      # preflight only
         cellenv submit stim_response -p @params.json --device CL1-A --wait
         cellenv jobs | cellenv job <id> | cellenv cancel <id> | cellenv download <id>
"""
import argparse
import json
import sys

from . import LocalRunner, load_backend
from .templates import REGISTRY


def _params(s: str) -> dict:
    return json.load(open(s[1:])) if s.startswith("@") else json.loads(s)


def _remote(a) -> int:
    from .client import CellenvError, Client, save_login
    if a.cmd == "login":
        c = Client(a.url, a.token)
        try:
            me = c.me()
        except CellenvError as e:
            print(f"login failed: {e}", file=sys.stderr)
            return 1
        path = save_login(c.url, a.token)
        print(f"logged in to {c.url} ({me.get('lab')}) as {me['name']} [{me['role']}]; saved to {path}")
        return 0
    c = Client()
    try:
        if a.cmd == "jobs":
            for j in c.jobs(a.state, a.limit):
                sim = " SIM" if j["simulated"] else ""
                print(f"{j['id']}  {j['state']:<9} {j['template']:<20} {j['device_name']}/{j['culture_label']}{sim}  {j.get('code') or ''}")
        elif a.cmd == "job":
            print(json.dumps(c.job(a.id), indent=1, ensure_ascii=False))
        elif a.cmd == "cancel":
            print(c.cancel(a.id, a.reason)["state"])
        elif a.cmd == "download":
            print(c.download(a.id, a.out or f"{a.id}.tar.gz"))
        elif a.cmd == "check":
            v = c.validate(a.template, _params(a.params), a.device, a.culture, a.project)
            for ch in v["checks"]:
                print(f"{'ok ' if ch['ok'] else 'NO '} {ch['code']:<15} {ch['message']}  [{', '.join(ch['source'])}]")
            for err in v["spec_errors"]:
                print(f"NO  SPEC_INVALID    {err}")
            for code, f in v.get("fixes", {}).items():
                print(f"fix {code}: set {f['param']} = {f['value']}")
            return 0 if v["allowed"] else 2
        elif a.cmd == "submit":
            job = c.submit(a.template, _params(a.params), a.device, a.culture, a.project)
            if job["state"] == "REJECTED":
                print(f"{job['id']} REJECTED {job['error']}", file=sys.stderr)
                return 2
            print(f"{job['id']} {job['state']}", file=sys.stderr)
            if a.wait:
                job = c.wait(job["id"])
            print(json.dumps({"job": job["id"], "state": job["state"], "error": job["error"], "simulated": job["simulated"],
                              "summary": job.get("summary")}, ensure_ascii=False))
            return 0 if job["state"] in ("COMPLETED", "QUEUED", "ASSIGNED", "RUNNING") else 1
    except CellenvError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="cellenv", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a template locally")
    r.add_argument("template"); r.add_argument("-p", "--params", default="{}", help="JSON string or @file.json")
    r.add_argument("--backend", default="sim"); r.add_argument("--out", default="cellenv-runs")
    r.add_argument("--seed", type=int, default=None)
    s = sub.add_parser("schema", help="print a template's parameter schema and envelope"); s.add_argument("template")
    sub.add_parser("templates", help="list templates")

    lg = sub.add_parser("login", help="save a server address and token"); lg.add_argument("url"); lg.add_argument("--token")
    js = sub.add_parser("jobs", help="list jobs on the server"); js.add_argument("--state"); js.add_argument("--limit", type=int, default=30)
    j1 = sub.add_parser("job", help="show one job"); j1.add_argument("id")
    cn = sub.add_parser("cancel", help="cancel a job"); cn.add_argument("id"); cn.add_argument("--reason", default="")
    dl = sub.add_parser("download", help="download a job's result bundle"); dl.add_argument("id"); dl.add_argument("-o", "--out")
    for name, helptext in (("check", "preflight a job on the server without submitting"), ("submit", "submit a job to the server")):
        x = sub.add_parser(name, help=helptext)
        x.add_argument("template"); x.add_argument("-p", "--params", default="{}")
        x.add_argument("--device"); x.add_argument("--culture"); x.add_argument("--project")
        if name == "submit":
            x.add_argument("--wait", action="store_true", help="wait until the job ends")
    a = p.parse_args(argv)
    if a.cmd in ("login", "jobs", "job", "cancel", "download", "check", "submit"):
        return _remote(a)
    if a.cmd == "templates":
        print("\n".join(f"{k}@{v.version}  {v.title}" for k, v in REGISTRY.items())); return 0
    tpl = REGISTRY[a.template.split("@")[0]]
    if a.cmd == "schema":
        print(json.dumps(tpl.schema(), indent=1)); return 0
    opts = {"seed": a.seed} if a.seed is not None and a.backend == "sim" else {}
    runner = LocalRunner(load_backend(a.backend), a.out, device_options=opts)
    job = runner.submit(tpl, **_params(a.params))
    if job.state.value == "REJECTED":
        print(job.error, file=sys.stderr); return 2
    job = runner.run_all()[0]
    print(json.dumps({"job": job.id, "state": job.state.value, "error": job.error, "output": job.output_dir}))
    return 0 if job.state.value == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
