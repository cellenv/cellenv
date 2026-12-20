"""Write a CycloneDX SBOM of what an installed cellenv actually consists of.

    uv run python scripts/sbom.py                 # -> dist/cellenv-<version>-sbom.cdx.json
    uv run python scripts/sbom.py --check         # just say what it would contain

A lab that has to clear software before it touches a culture is usually asked what is inside it. The answer
is the installed environment, not the dependency list in a pyproject: that is where the resolved versions
and licences are. The SBOM is generated from a synced environment for that reason, and it is published with
each release and signed alongside the wheels.

It names the environment it was generated from, so an SBOM from a machine with the dev or docs groups
installed would list those too. The release pipeline syncs with `--no-dev` before calling this.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version() -> str:
    with open(ROOT / "packages" / "cellenv-core" / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--check", action="store_true", help="report the contents, write nothing")
    a = ap.parse_args()

    out = a.out or ROOT / "dist" / f"cellenv-{version()}-sbom.cdx.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    venv = Path(sys.prefix)

    r = subprocess.run(["uv", "run", "--with", "cyclonedx-bom", "--no-project",
                        "cyclonedx-py", "environment", str(venv), "--output-format", "JSON"],
                       capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        print(r.stderr.strip()[-2000:], file=sys.stderr)
        return 1
    doc = json.loads(r.stdout)

    # The same identity a run records and a gateway serves, carried on the release artifact, so "which
    # software was this run carried out under?" and "which release is that?" become one comparison.
    sys.path.insert(0, str(ROOT / "packages" / "cellenv-core" / "src"))
    from cellenv import provenance
    env = provenance.environment(full=False)
    doc.setdefault("properties", []).append({"name": "cellenv:environment-digest", "value": env["digest"]})

    components = doc.get("components", [])
    ours = sorted(c["name"] for c in components if c["name"].startswith("cellenv"))
    unlicensed = sorted(c["name"] for c in components if not c.get("licenses"))
    if not ours:
        print(f"sbom: {venv} has no cellenv packages installed; sync the workspace first", file=sys.stderr)
        return 1

    print(f"sbom: {len(components)} components from {venv.name}, "
          f"{len(ours)} of them ours ({', '.join(ours)}); environment digest {env['digest'][:12]}")
    if unlicensed:
        # Not fatal: a missing licence in a dependency's metadata is that project's gap, not a reason to
        # refuse to describe it. It is worth saying out loud, because somebody has to chase it.
        print(f"sbom: no licence recorded for {len(unlicensed)}: {', '.join(unlicensed)}")
    if a.check:
        return 0

    out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    try:
        shown = out.relative_to(ROOT)
    except ValueError:
        shown = out
    print(f"sbom: wrote {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
