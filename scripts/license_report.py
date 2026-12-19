"""Print the license of every runtime dependency of the published packages.

    uv run python scripts/license_report.py            # table
    uv run python scripts/license_report.py --check    # fail on a license outside the allowlist

Compare the output with THIRD_PARTY_NOTICES.md before a release.
"""
import importlib.metadata as md
import re
import sys

CHECK = "--check" in sys.argv
roots = ["cellenv-server", "cellenv-cl"]
skip = set()
seen, order, bad = set(), [], []
ALLOWED = re.compile(r"MIT|BSD|Apache|PSF|ISC|0BSD|Zlib|CC0")
DENIED = re.compile(r"GPL|SSPL|-NC|BUSL")
def walk(name, extra=None):
    key = re.sub(r"[-_.]+", "-", name).lower()
    if key in seen: return
    try: d = md.distribution(name)
    except md.PackageNotFoundError: return
    seen.add(key); order.append(d)
    for req in d.requires or []:
        m = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?", req)
        marker = req.split(";", 1)[1] if ";" in req else ""
        if ("extra ==" in marker and not (extra and f'"{extra}"' in marker.replace("'", '"'))
                and not ("standard" in marker and key == "uvicorn")):   # include uvicorn[standard] extras
            continue
        if "sys_platform == \"win32\"" in marker or "platform_system == \"Windows\"" in marker: continue
        walk(m.group(1), "standard" if (m.group(2) and "standard" in m.group(2)) else None)
for r in roots: walk(r)
for d in sorted(order, key=lambda d: d.metadata["Name"].lower()):
    n = d.metadata["Name"]
    if n in skip: continue
    lic = d.metadata.get("License-Expression") or ""
    if not lic:
        cls = [c.split("::")[-1].strip() for c in d.metadata.get_all("Classifier") or [] if c.startswith("License ::")]
        lic = "; ".join(cls) or (d.metadata.get("License") or "?").splitlines()[0][:60]
    print(f"{n}\t{d.version}\t{lic}")
    if CHECK and not n.startswith("cellenv-") and (DENIED.search(lic) or not ALLOWED.search(lic)):
        bad.append(n)
if CHECK:
    if bad:
        sys.exit("not on the allowlist: " + ", ".join(bad))
    print("license-report: ok")
