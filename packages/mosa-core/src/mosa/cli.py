import argparse, json, sys
from . import LocalRunner, load_backend
from .templates import REGISTRY


def main(argv=None):
    p = argparse.ArgumentParser(prog="mosa")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a template locally")
    r.add_argument("template"); r.add_argument("-p", "--params", default="{}", help="JSON string or @file.json")
    r.add_argument("--backend", default="sim"); r.add_argument("--out", default="mosa-runs")
    r.add_argument("--seed", type=int, default=None)
    s = sub.add_parser("schema", help="print a template's parameter schema and envelope"); s.add_argument("template")
    sub.add_parser("templates", help="list templates")
    a = p.parse_args(argv)
    if a.cmd == "templates":
        print("\n".join(f"{k}@{v.version}" for k, v in REGISTRY.items())); return 0
    tpl = REGISTRY[a.template.split("@")[0]]
    if a.cmd == "schema":
        print(json.dumps(tpl.schema(), indent=1)); return 0
    params = json.load(open(a.params[1:])) if a.params.startswith("@") else json.loads(a.params)
    opts = {"seed": a.seed} if a.seed is not None and a.backend == "sim" else {}
    runner = LocalRunner(load_backend(a.backend), a.out, device_options=opts)
    job = runner.submit(tpl, **params)
    if job.state.value == "REJECTED":
        print(job.error, file=sys.stderr); return 2
    job = runner.run_all()[0]
    print(json.dumps({"job": job.id, "state": job.state.value, "error": job.error, "output": job.output_dir}))
    return 0 if job.state.value == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
