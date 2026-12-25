"""cellenv-envelope CLI: inspect, combine and verify without writing code."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import unknown_key, verify_chain
from .policy import Policy


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cellenv-envelope")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="print a policy, as in force at a health score"); s.add_argument("policy"); s.add_argument("--health", type=float)
    c = sub.add_parser("combine", help="intersect policies (strictest wins)"); c.add_argument("policies", nargs="+")
    v = sub.add_parser("verify", help="verify an audit log hash chain"); v.add_argument("log")
    v.add_argument("--key", action="append", help="a signing key; repeat it for a log signed with more than one")
    v.add_argument("--head", help="hash the log must end at (default: audit_head in a manifest.json beside the log)")
    k = sub.add_parser("conformance", help="run the cellenv-envelope/1 conformance suite against this implementation")
    k.add_argument("--suite", help="directory of case files (default: the suite that ships with this package)")
    k.add_argument("--list", action="store_true", help="print what the suite covers and run nothing")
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
    elif a.cmd == "conformance":
        from .conformance import load, run
        suite = Path(a.suite) if a.suite else None
        if a.list:
            for case in load(suite):
                print(f"{case['kind']:15} {case['name']}" + (f"\n{'':16}{case['about']}" if case.get("about") else ""))
            return 0
        results = run(suite)
        for r in results:
            if not r.ok:
                print(f"FAIL {r.kind:15} {r.name}: {r.detail}")
        bad = [r for r in results if not r.ok]
        kinds = sorted({r.kind for r in results})
        print(f"conformance: {len(results) - len(bad)}/{len(results)} cases pass ({', '.join(kinds)})")
        return 1 if bad else 0
    elif a.cmd == "verify":
        with open(a.log) as f:
            entries = [json.loads(l) for l in f if l.strip()]
        head, manifest = a.head, Path(a.log).with_name("manifest.json")
        if head is None and manifest.is_file():
            head = (json.loads(manifest.read_text()).get("safety") or {}).get("audit_head")
        keys = [k.encode() for k in a.key or ()]
        bad = verify_chain(entries, keys, head)
        missing = unknown_key(entries[bad], keys) if keys and bad is not None and bad < len(entries) else None
        print("intact" if bad is None else f"broken at seq {bad}"
              + (" (the log does not end at the recorded head)" if bad == len(entries) else "")
              + (f" (signed with key {missing}, which was not given)" if missing else ""))
        return 0 if bad is None else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
