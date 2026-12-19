"""cellenv-envelope CLI: inspect, combine and verify without writing code."""
from __future__ import annotations

import argparse
import json
import sys

from .audit import verify_chain
from .policy import Policy


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cellenv-envelope")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="print a policy, as in force at a health score"); s.add_argument("policy"); s.add_argument("--health", type=float)
    c = sub.add_parser("combine", help="intersect policies (strictest wins)"); c.add_argument("policies", nargs="+")
    v = sub.add_parser("verify", help="verify an audit log hash chain"); v.add_argument("log"); v.add_argument("--key")
    a = ap.parse_args(argv)
    if a.cmd == "show":
        p = Policy.load(a.policy)
        if a.health is not None:
            p = p.scaled(a.health)
        print(json.dumps({**p.to_dict(), "digest": p.digest}, indent=1))
    elif a.cmd == "combine":
        p = Policy.load(a.policies[0])
        for path in a.policies[1:]:
            p = p.intersect(Policy.load(path))
        print(json.dumps({**p.to_dict(), "digest": p.digest}, indent=1))
    elif a.cmd == "verify":
        with open(a.log) as f:
            entries = [json.loads(l) for l in f if l.strip()]
        bad = verify_chain(entries, a.key.encode() if a.key else None)
        print("intact" if bad is None else f"broken at seq {bad}")
        return 0 if bad is None else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
