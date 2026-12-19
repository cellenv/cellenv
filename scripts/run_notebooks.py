"""Execute every notebook in examples/notebooks and fail on the first error.

    uv run --group notebooks python scripts/run_notebooks.py [--inplace]

Each notebook runs in its own temporary folder, so the runs it makes are thrown away. Outputs are not saved
unless --inplace is passed (used when refreshing the figures a reader sees on GitHub).
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = sorted((ROOT / "examples" / "notebooks").glob("*.ipynb"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inplace", action="store_true", help="save the executed outputs back into the notebooks")
    a = ap.parse_args()
    if not NOTEBOOKS:
        print("no notebooks found", file=sys.stderr)
        return 1

    failed = 0
    for path in NOTEBOOKS:
        nb = nbformat.read(path, as_version=4)
        started = time.time()
        with tempfile.TemporaryDirectory(prefix="cellenv-nb-") as work:
            client = NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": work}})
            try:
                client.execute()
            except CellExecutionError as e:
                print(f"FAIL  {path.name}\n{e}", file=sys.stderr)
                failed += 1
                continue
        print(f"ok    {path.name}  {len(nb.cells)} cells, {time.time() - started:.1f}s")
        if a.inplace:
            nbformat.write(nb, path)

    print(f"\n{len(NOTEBOOKS) - failed}/{len(NOTEBOOKS)} notebooks ran")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
