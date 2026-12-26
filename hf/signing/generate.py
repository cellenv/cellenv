"""Build the `gateway-signing-conformance` dataset: the cases for signed gateway messages, one row per case.

    uv run python hf/signing/generate.py        # writes hf/out/signing/

The rows are the cases that ship in `cellenv-protocol`, not a copy kept by hand.
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from cellenv_protocol.conformance import SUITE_DIR, run

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "hf" / "out" / "signing"


def build(out: Path) -> dict:
    shutil.rmtree(out, ignore_errors=True)
    (out / "data").mkdir(parents=True)
    (out / "suite").mkdir()
    rows = []
    for path in sorted(SUITE_DIR.glob("*.json")):
        shutil.copy(path, out / "suite" / path.name)
        doc = json.loads(path.read_text())
        # The case stays one JSON string: each kind has its own fields.
        rows += [{"name": c["name"], "kind": c["kind"], "about": c["about"], "spec": doc["spec"], "file": path.name,
                  "case": json.dumps(c)} for c in doc["cases"]]
    failed = [r.name for r in run(out / "suite") if not r.ok]
    if failed:
        sys.exit(f"signing: the reference implementation fails {failed}")
    with open(out / "data" / "cases.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    stats = {"cellenv_protocol": version("cellenv-protocol"), "cases": len(rows),
             "kinds": dict(sorted(Counter(r["kind"] for r in rows).items()))}
    (out / "stats.json").write_text(json.dumps(stats, indent=1) + "\n")
    for src in (HERE / "README.md", HERE / "verify.mjs", ROOT / "LICENSE", ROOT / "NOTICE"):
        shutil.copy(src, out / src.name)
    return stats


if __name__ == "__main__":
    print(json.dumps(build(OUT)))
