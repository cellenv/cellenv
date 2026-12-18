"""License boundary (design doc, 확장 규칙): Cortical Labs' `cl` API may only be imported inside
agents/cellenv-agent-cl. Everything else must stay free of it so it can be released under Apache-2.0."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = ROOT / "agents" / "cellenv-agent-cl"
SKIP = {".venv", "node_modules", ".git", "dist", "cellenv-runs", "cellenv-data"}
PATTERN = re.compile(r"^\s*(import\s+cl(\s|\.|$|,)|from\s+cl(\s|\.))", re.M)


def main() -> int:
    bad = []
    for p in ROOT.rglob("*.py"):
        if SKIP & set(p.relative_to(ROOT).parts) or ALLOWED in p.parents:
            continue
        for m in PATTERN.finditer(p.read_text(errors="ignore")):
            line = p.read_text(errors="ignore")[: m.start()].count("\n") + 1
            bad.append(f"{p.relative_to(ROOT)}:{line}: {m.group(0).strip()}")
    if bad:
        print("`cl` imported outside agents/cellenv-agent-cl:\n  " + "\n  ".join(bad))
        return 1
    print("license boundary ok: `cl` is imported only in agents/cellenv-agent-cl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
