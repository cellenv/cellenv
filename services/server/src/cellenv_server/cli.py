"""cellenv-server            run the lab server (settings from CELLENV_* environment variables)
cellenv-server user add NAME --role researcher|approver|operator|admin   prints the user's token once
cellenv-server device add NAME [--kind cl1]                             prints the device agent token once
"""
import argparse
import sys

import uvicorn

from .core.config import get_settings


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
    a = ap.parse_args(argv)
    from .services.lab import Lab
    lab = Lab(get_settings())
    try:
        if a.what == "user":
            user, token = lab.users.create(a.name, a.role)
            print(f"user {user['name']} ({user['role']}) created. Token (shown once):\n{token}")
        else:
            dev, token = lab.inventory.register_device(a.name, a.kind)
            print(f"device {dev['name']} ({dev['kind']}) registered. Agent token (shown once):\n{token}")
    finally:
        lab.db.close()
