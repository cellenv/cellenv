"""Every released package carries the same version, in pyproject.toml and in __version__, and it matches the tag.
The citation files carry it too, with the release date the changelog gives.

    python scripts/check_versions.py            # all versions agree
    python scripts/check_versions.py v0.1.0     # ... and equal the tag (release workflow)
    python scripts/check_versions.py --set 0.2.0   # bump them all
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECTS = ["packages/cellenv-envelope", "packages/cellenv-core", "packages/cellenv-protocol",
              "services/server"]
INITS = ["packages/cellenv-envelope/src/cellenv_envelope/__init__.py", "packages/cellenv-core/src/cellenv/__init__.py",
         "packages/cellenv-protocol/src/cellenv_protocol/__init__.py", "services/server/src/cellenv_server/__init__.py"]
CONSOLE = "web/console/package.json"
CITATION = "CITATION.cff"
CODEMETA = "codemeta.json"
CHANGELOG = "CHANGELOG.md"
PY_RE = re.compile(r'^version = "([^"]+)"', re.M)
INIT_RE = re.compile(r'^__version__ = "([^"]+)"', re.M)
CFF_RE = re.compile(r"^version: (\S+)", re.M)
CFF_DATE_RE = re.compile(r"^date-released: (\S+)", re.M)
DEP_RE = re.compile(r'"(cellenv(?:-[a-z]+)?)>=([0-9.]+),<([0-9.]+)"')


def found() -> dict[str, str]:
    out = {}
    for p in PYPROJECTS:
        out[f"{p}/pyproject.toml"] = PY_RE.search((ROOT / p / "pyproject.toml").read_text()).group(1)
    for p in INITS:
        out[p] = INIT_RE.search((ROOT / p).read_text()).group(1)
    out[CONSOLE] = json.loads((ROOT / CONSOLE).read_text())["version"]
    out[CITATION] = CFF_RE.search((ROOT / CITATION).read_text()).group(1)
    out[CODEMETA] = json.loads((ROOT / CODEMETA).read_text())["version"]
    return out


def wrong_dates(v: str) -> list[str]:
    """The release date people cite is the one the changelog gives this version."""
    m = re.search(rf"^## \[{re.escape(v)}\] - (\S+)", (ROOT / CHANGELOG).read_text(), re.M)
    if not m:
        return [f"{CHANGELOG} has no dated entry for {v}"]
    dates = {CITATION: CFF_DATE_RE.search((ROOT / CITATION).read_text()).group(1),
             CODEMETA: json.loads((ROOT / CODEMETA).read_text())["datePublished"]}
    return [f"{path} says {d}, {CHANGELOG} says {m.group(1)}" for path, d in dates.items() if d != m.group(1)]


def set_all(v: str) -> None:
    for p in PYPROJECTS:
        f = ROOT / p / "pyproject.toml"
        f.write_text(PY_RE.sub(f'version = "{v}"', f.read_text(), count=1))
    for p in INITS:
        f = ROOT / p
        f.write_text(INIT_RE.sub(f'__version__ = "{v}"', f.read_text(), count=1))
    f = ROOT / CONSOLE
    f.write_text(re.sub(r'"version": "[^"]+"', f'"version": "{v}"', f.read_text(), count=1))
    f = ROOT / CITATION
    today = date.today().isoformat()
    f.write_text(CFF_DATE_RE.sub(f"date-released: {today}", CFF_RE.sub(f"version: {v}", f.read_text(), count=1), count=1))
    f = ROOT / CODEMETA
    f.write_text(re.sub(r'"datePublished": "[^"]+"', f'"datePublished": "{today}"',
                        re.sub(r'"version": "[^"]+"', f'"version": "{v}"', f.read_text(), count=1), count=1))
    print(f"set {len(PYPROJECTS) + len(INITS) + 3} files to {v}; check the >=x,<y pins between packages, then `uv lock`")


def main(argv: list[str]) -> int:
    if argv[:1] == ["--set"]:
        set_all(argv[1])
        return 0
    versions = found()
    distinct = set(versions.values())
    for path, v in versions.items():
        print(f"{v:<10} {path}")
    if len(distinct) != 1:
        print(f"check_versions: versions disagree: {sorted(distinct)}", file=sys.stderr)
        return 1
    v = distinct.pop()
    major_minor = tuple(int(x) for x in v.split(".")[:2])
    for p in PYPROJECTS:   # inter-package pins must admit the version being released
        for name, lo, hi in DEP_RE.findall((ROOT / p / "pyproject.toml").read_text()):
            lo_t, hi_t = tuple(int(x) for x in lo.split(".")[:2]), tuple(int(x) for x in hi.split(".")[:2])
            if not (lo_t <= major_minor < hi_t):
                print(f"check_versions: {p} pins {name}>={lo},<{hi}, which excludes {v}", file=sys.stderr)
                return 1
    if wrong := wrong_dates(v):
        print("check_versions: release dates disagree: " + "; ".join(wrong), file=sys.stderr)
        return 1
    if argv:
        tag = argv[0].removeprefix("refs/tags/").removeprefix("v")
        if tag != v:
            print(f"check_versions: tag v{tag} does not match package version {v}", file=sys.stderr)
            return 1
    print(f"check_versions: all {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
