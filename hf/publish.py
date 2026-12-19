"""Create or update the Hugging Face repositories from hf/out (build them first).

    uv run python hf/build_space.py && uv run python hf/dataset/generate.py
    uv run --with huggingface_hub python hf/publish.py --org cellenv            # all three
    uv run --with huggingface_hub python hf/publish.py --org cellenv --only space --dry-run

Token: HF_TOKEN, or the one saved by `hf auth login`. It needs write access to the organization.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "hf" / "out"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="cellenv")
    ap.add_argument("--only", choices=["card", "space", "dataset"], action="append")
    ap.add_argument("--message", default=None, help="commit message")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    from huggingface_hub import HfApi

    version = (ROOT / "packages/cellenv-core/src/cellenv/__init__.py").read_text().split('__version__ = "')[1].split('"')[0]
    msg = a.message or f"cellenv {version}"
    targets = {
        "card": (f"{a.org}/README", "space", ROOT / "hf" / "org-card"),
        "space": (f"{a.org}/envelope-playground", "space", OUT / "space"),
        "dataset": (f"{a.org}/sim-runs", "dataset", OUT / "dataset"),
    }
    api = HfApi()
    for key in a.only or list(targets):
        repo, kind, folder = targets[key]
        if not (folder / "README.md").is_file():
            sys.exit(f"publish: {folder} is not built (README.md missing)")
        print(f"{'would upload' if a.dry_run else 'uploading'} {folder} -> {kind}s/{repo}")
        if a.dry_run:
            continue
        api.create_repo(repo, repo_type=kind, space_sdk="static" if kind == "space" else None, exist_ok=True)
        api.upload_folder(repo_id=repo, repo_type=kind, folder_path=str(folder), commit_message=msg,
                          delete_patterns=["*.whl"] if key == "space" else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
