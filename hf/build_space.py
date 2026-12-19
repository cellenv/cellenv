"""Assemble the envelope playground Space in hf/out/space: the page, its card and the cellenv-envelope wheel.

    uv run python hf/build_space.py
    cd hf/out/space && python -m http.server 8766     # try it at http://localhost:8766
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "hf" / "space", ROOT / "hf" / "out" / "space"


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(OUT), str(ROOT / "packages" / "cellenv-envelope")],
                   check=True, capture_output=True)
    (OUT / ".gitignore").unlink(missing_ok=True)   # uv build writes "*" here; the Hub upload honours it
    wheel = next(OUT.glob("cellenv_envelope-*.whl")).name
    html = (SRC / "index.html").read_text()
    html, n = re.subn(r'const WHEEL = "[^"]+"', f'const WHEEL = "{wheel}"', html)
    if n != 1:
        sys.exit("build_space: WHEEL constant not found in index.html")
    (OUT / "index.html").write_text(html)
    shutil.copy(SRC / "README.md", OUT / "README.md")
    # The Space is a distribution of its own: Apache-2.0 section 4 wants the licence shipped with it, and a
    # reader should not have to open the wheel to find it.
    shutil.copy(ROOT / "LICENSE", OUT / "LICENSE")
    shutil.copy(ROOT / "NOTICE", OUT / "NOTICE")
    print(f"build_space: {OUT} ({wheel})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
