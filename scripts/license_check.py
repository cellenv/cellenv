"""No vendor SDK is imported anywhere in this repository.

Device adapters live in their own packages (`cellenv init backend`), so a vendor's SDK is never a dependency
of anything released from here. That keeps every package in this repository releasable under Apache-2.0,
whatever terms a vendor attaches to its own SDK, and it is what lets the whole tree be read and audited
without an account or a licence from anyone.

Adding a vendor here is not a matter of adding a name below: it moves the vendor's terms onto this
repository. Write the adapter as its own package instead.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".venv", "node_modules", ".git", "dist", "site", "cellenv-runs", "cellenv-data"}

# Vendor SDKs whose terms are not Apache-2.0 and are not ours to redistribute.
VENDORS = {
    "cl": "Cortical Labs (cl-sdk)",
    "finalspark": "FinalSpark Neuroplatform",
}
_NAMES = "|".join(VENDORS)
PATTERN = re.compile(rf"^\s*(?:import\s+({_NAMES})(?:\s|\.|$|,)|from\s+({_NAMES})(?:\s|\.))", re.M)


def main() -> int:
    bad = []
    for p in sorted(ROOT.rglob("*.py")):
        if SKIP & set(p.relative_to(ROOT).parts):
            continue
        text = p.read_text(errors="ignore")
        for m in PATTERN.finditer(text):
            name = m.group(1) or m.group(2)
            bad.append(f"{p.relative_to(ROOT)}:{text[: m.start()].count(chr(10)) + 1}: "
                       f"{m.group(0).strip()}  ({VENDORS[name]})")
    if bad:
        print("vendor SDK imported in this repository:\n  " + "\n  ".join(bad), file=sys.stderr)
        print("\nAdapters belong in their own package: cellenv init backend <vendor>", file=sys.stderr)
        return 1
    print(f"license boundary ok: no vendor SDK ({', '.join(VENDORS)}) is imported here")
    return 0


if __name__ == "__main__":
    sys.exit(main())
