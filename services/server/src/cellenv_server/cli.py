"""cellenv-server            run the lab server (settings from CELLENV_* environment variables)
cellenv-server user add NAME --role researcher|approver|operator|admin   prints the user's token once
cellenv-server device add NAME [--kind cl1]                             prints the device agent token once
cellenv-server culture add LABEL --device ID|NAME                       a device cannot run a job without one
cellenv-server culture describe LABEL [--species S] [--cell-line L] [--cell-type T]
"""
import argparse
import sys

import uvicorn

from cellenv.terms import label

from .core.config import get_settings


def _described(a) -> dict:
    return {"species": a.species, "cell_line": a.cell_line, "cell_type": a.cell_type}


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] == "serve":
        s = get_settings()   # fails fast on bad config (e.g. exposed host without CELLENV_API_TOKEN)
        uvicorn.run("cellenv_server.main:create_app", factory=True, host=s.host, port=s.port,
                    log_config=None, timeout_graceful_shutdown=30)
        return
    ap = argparse.ArgumentParser(prog="cellenv-server", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    u = sub.add_parser("user").add_subparsers(dest="op", required=True).add_parser("add")
    u.add_argument("name")
    u.add_argument("--role", required=True, choices=["researcher", "approver", "operator", "admin"])
    d = sub.add_parser("device").add_subparsers(dest="op", required=True).add_parser("add")
    d.add_argument("name")
    d.add_argument("--kind", default="cl1")
    # Registering a device is not enough to run anything: a job needs an active culture on it, and the
    # error when there is none ("no active culture") is a long way from the command that fixes it.
    what = argparse.ArgumentParser(add_help=False)
    what.add_argument("--species", help="a name (human) or an id (NCBITaxon:9606)")
    what.add_argument("--cell-line", help='a name, a Cellosaurus id, or both ("KOLF2.1J (CVCL_B5P3)")')
    what.add_argument("--cell-type", help="a name (glutamatergic neuron) or an id (CL:0000679)")
    cs = sub.add_parser("culture").add_subparsers(dest="op", required=True)
    cs.add_parser("describe", parents=[what], help="replace what is recorded about a culture").add_argument("label")
    c = cs.add_parser("add", parents=[what])
    c.add_argument("label")
    c.add_argument("--device", required=True, help="device id or name")
    c.add_argument("--notes", default=None)
    a = ap.parse_args(argv)
    from .services.inventory import InventoryError
    from .services.lab import Lab
    lab = Lab(get_settings())
    try:
        if a.what == "user":
            user, token = lab.users.create(a.name, a.role)
            print(f"user {user['name']} ({user['role']}) created. Token (shown once):\n{token}")
        elif a.what == "culture" and a.op == "describe":
            cul = lab.inventory.describe(a.label, _described(a), {"name": "the server's command line"})
            print(f"culture {cul['label']}: " + (", ".join(label(t) for t in (cul["description"] or {}).values()) or "no description"))
        elif a.what == "culture":
            dev = lab.inventory.device(a.device)
            if dev is None:
                raise SystemExit(f"no such device: {a.device}")
            # No health flag: a health score comes from a baseline measurement, not from whoever typed
            # the command. Until the first run records one it is unset, and policies treat that as full.
            cul = lab.inventory.add_culture(a.label, dev["id"], None, a.notes, _described(a))
            print(f"culture {cul['label']} ({cul['id']}) added on {dev['name']}")
        else:
            dev, token = lab.inventory.register_device(a.name, a.kind)
            print(f"device {dev['name']} ({dev['kind']}) registered. Agent token (shown once):\n{token}")
    except InventoryError as e:
        raise SystemExit(str(e)) from None
    finally:
        lab.db.close()
