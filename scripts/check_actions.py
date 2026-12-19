"""Every `uses:` in .github/workflows points at a tag that exists.

    uv run python scripts/check_actions.py

A workflow that names a tag nobody published fails at "Set up job", before a single step runs, and the error
says nothing about the change under review. GitHub publishes moving major tags for most actions but not for
all of them, and not for every major, so this asks the API instead of assuming.

Needs network. With no network, or when the API rate-limits an unauthenticated caller, it says so and passes:
it is a guard, not a gate.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
USES = re.compile(r"^\s*-?\s*uses:\s*([A-Za-z0-9._-]+/[A-Za-z0-9._/-]+)@([A-Za-z0-9._/-]+)\s*$", re.M)
API = "https://api.github.com/repos/{owner}/{repo}/git/matching-refs/{kind}/{ref}"


def _headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "cellenv-ci-check"}
    # Unauthenticated callers get 60 requests an hour, which this check can exhaust. In Actions, pass
    # GITHUB_TOKEN; the token is only used to raise that limit.
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _matches(owner: str, repo: str, kind: str, ref: str) -> bool | None:
    req = urllib.request.Request(API.format(owner=owner, repo=repo, kind=kind, ref=ref), headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            refs = json.load(r)
    except urllib.error.HTTPError as e:
        return None if e.code in (401, 403, 429) else False
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    # matching-refs is a prefix match: v7 also matches v7.0.1, so require the ref itself.
    return any(x["ref"] == f"refs/{kind}/{ref}" for x in refs)


def ref_exists(owner: str, repo: str, ref: str) -> bool | None:
    """True, False, or None when the question could not be asked (offline, rate limit).

    A `uses:` ref may be a tag or a branch: pypa/gh-action-pypi-publish@release/v1 is a branch."""
    for kind in ("tags", "heads"):
        found = _matches(owner, repo, kind, ref)
        if found is None or found:
            return found
    return False


def main() -> int:
    seen: dict[tuple[str, str], set[str]] = {}
    for wf in sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml")):
        for path, ref in USES.findall(wf.read_text()):
            owner, repo, *_ = path.split("/")
            seen.setdefault(((f"{owner}/{repo}"), ref), set()).add(wf.name)

    bad, unknown = [], []
    for (repo, ref), files in sorted(seen.items()):
        owner, name = repo.split("/")
        ok = ref_exists(owner, name, ref)
        mark = {True: "ok   ", False: "MISSING", None: "?    "}[ok]
        print(f"{mark}  {repo}@{ref}  ({', '.join(sorted(files))})")
        (bad if ok is False else unknown if ok is None else []).append(f"{repo}@{ref}")

    if bad:
        print(f"\ncheck_actions: {len(bad)} tag(s) do not exist: {', '.join(bad)}", file=sys.stderr)
        print("Pin a release that exists (for example astral-sh/setup-uv@v10.4.2); not every action "
              "publishes a moving major tag.", file=sys.stderr)
        return 1
    if unknown:
        print(f"\ncheck_actions: could not check {len(unknown)} (offline or rate-limited); the rest exist")
        return 0
    print(f"\ncheck_actions: all {len(seen)} action refs exist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
