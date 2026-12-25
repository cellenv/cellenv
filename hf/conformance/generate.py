"""Build the `envelope-conformance` dataset: the cellenv-envelope/1 conformance suite, one row per case.

    uv run python hf/conformance/generate.py        # writes hf/out/conformance/

The rows are the cases that ship in `cellenv-envelope`, not a copy kept by hand. `suite/` holds the original
files, byte for byte, for a runner that reads the suite the way the package does.
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import Counter
from pathlib import Path

from cellenv_envelope import __version__
from cellenv_envelope.conformance import run, suite_dir

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "hf" / "out" / "conformance"


def build(out: Path) -> dict:
    shutil.rmtree(out, ignore_errors=True)
    (out / "data").mkdir(parents=True)
    (out / "suite").mkdir()
    rows = []
    for path in sorted(suite_dir().glob("*.json")):
        shutil.copy(path, out / "suite" / path.name)
        doc = json.loads(path.read_text())
        for case in doc["cases"]:
            # The case stays one JSON string: each kind has its own fields, and a table would fill the ones a
            # case leaves out with null, which a policy reader must not mistake for a stated limit.
            rows.append({"name": case["name"], "kind": case["kind"], "about": case.get("about", ""),
                         "spec": doc["spec"], "file": path.name, "case": json.dumps(case)})
    failed = [r.name for r in run(out / "suite") if not r.ok]
    if failed:
        sys.exit(f"conformance: the reference implementation fails {failed}")
    with open(out / "data" / "cases.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    stats = {"cellenv_envelope": __version__, "cases": len(rows), "kinds": dict(sorted(Counter(r["kind"] for r in rows).items()))}
    (out / "stats.json").write_text(json.dumps(stats, indent=1) + "\n")
    shutil.copy(Path(__file__).with_name("README.md"), out / "README.md")
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    shutil.copy(ROOT / "NOTICE", out / "NOTICE")
    return stats


if __name__ == "__main__":
    print(json.dumps(build(OUT)))
