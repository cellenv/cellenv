"""Create or update the Hugging Face repositories from hf/out (build and check them first: `make hf`).

    make hf
    uv run --with huggingface_hub python hf/publish.py --org cellenv            # all of them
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
    ap.add_argument("--only", choices=["space", "dataset", "conformance", "signing", "evoked", "model", "card"], action="append")
    ap.add_argument("--message", default=None, help="commit message")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    from huggingface_hub import HfApi

    version = (ROOT / "packages/cellenv-core/src/cellenv/__init__.py").read_text().split('__version__ = "')[1].split('"')[0]
    msg = a.message or f"cellenv {version}"
    targets = {
        "space": (f"{a.org}/envelope-playground", "space", OUT / "space"),
        "dataset": (f"{a.org}/sim-runs", "dataset", OUT / "dataset"),
        "conformance": (f"{a.org}/envelope-conformance", "dataset", OUT / "conformance"),
        "signing": (f"{a.org}/gateway-signing-conformance", "dataset", OUT / "signing"),
        "evoked": (f"{a.org}/sim-evoked", "dataset", OUT / "evoked"),
        "model": (f"{a.org}/sim-evoked-baseline", "model", OUT / "model"),
        "card": (f"{a.org}/README", "space", ROOT / "hf" / "org-card"),   # last: it links to the others
    }
    api = HfApi()
    for key in a.only or list(targets):
        repo, kind, folder = targets[key]
        if not (folder / "README.md").is_file():
            sys.exit(f"publish: {folder} is not built (README.md missing)")
        print(f"{'would upload' if a.dry_run else 'uploading'} {folder} -> {kind} {repo}")
        if a.dry_run:
            continue
        api.create_repo(repo, repo_type=kind, space_sdk="static" if kind == "space" else None, exist_ok=True)
        api.upload_folder(repo_id=repo, repo_type=kind, folder_path=str(folder), commit_message=msg)
        # A new static Space starts with a template index.html and style.css: remove what we did not upload
        # (the card Space must hold only README.md, or the template page is shown as the org card).
        local = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        stale = [f for f in api.list_repo_files(repo, repo_type=kind) if f not in local and f != ".gitattributes"]
        if stale:
            api.delete_files(repo, delete_patterns=stale, repo_type=kind, commit_message=f"remove {', '.join(stale)}")
            print(f"  removed {stale}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
