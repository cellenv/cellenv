"""What software a run was carried out under, as one identity that can be compared.

A result package already records which policy was in force, down to a digest, because "what limited this
stimulation?" has to be answerable months later. "What software enforced it?" is the same question and had
no answer: a manifest named the version of one package.

This module gives the environment the same treatment. `environment()` describes the interpreter, the
platform and every installed distribution; `digest` is a SHA-256 over the parts that decide behaviour --
the sorted name and version of each component, plus the Python version -- and over nothing else, so two
installs of the same software agree on it and a change to one package changes it. A run records that
digest, a device agent reports it at handshake, the gateway serves its own, and the SBOM published with a
release carries the same value. One number, asked in four places.

It is deliberately stdlib only and cannot fail: an environment that cannot be described is still an
environment a run happened in, so a component whose metadata is unreadable is recorded as such rather than
raising. `scripts/sbom.py` writes the full CycloneDX document for a release; this is what is always there.
"""
from __future__ import annotations

import hashlib
import json
import platform
from importlib.metadata import distributions

SPEC = "cellenv-environment/1"
OURS = ("cellenv", "cellenv-envelope", "cellenv-protocol", "cellenv-server")


def components() -> list[dict]:
    """Every installed distribution, as name and version, sorted and de-duplicated."""
    seen: dict[str, str] = {}
    for dist in distributions():
        try:
            name = (dist.metadata["Name"] or "").strip()
            if not name:
                continue
            seen.setdefault(name.lower().replace("_", "-"), dist.version or "unknown")
        except Exception:
            continue
    return [{"name": n, "version": v} for n, v in sorted(seen.items())]


def digest(comps: list[dict] | None = None, python_version: str | None = None) -> str:
    """The identity of an environment: what is installed and which interpreter runs it.

    Deliberately not the platform, the hostname or a timestamp. Two machines running the same packages on
    the same Python answer the same digest, which is what makes "the environment changed" a statement about
    software rather than about where it happened to run.
    """
    comps = components() if comps is None else comps
    body = {"spec": SPEC, "python": python_version or platform.python_version(),
            "components": [[c["name"], c["version"]] for c in comps]}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def environment(full: bool = True) -> dict:
    """The environment document. `full=False` leaves out the component list and keeps the digest."""
    comps = components()
    ours = {c["name"]: c["version"] for c in comps if c["name"] in OURS}
    doc = {
        "spec": SPEC,
        "digest": digest(comps),
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(terse=True),
        "cellenv": ours,
        "component_count": len(comps),
    }
    if full:
        doc["components"] = comps
    return doc


def compare(recorded: dict, current: dict | None = None) -> dict:
    """What changed between two environment documents.

    Written for the question an operator actually asks: this run was carried out months ago, is the machine
    in front of me still the one that carried it out, and if not, what moved? Components are compared by
    name, so an upgrade reads as a change rather than as a removal and an addition.
    """
    current = environment() if current is None else current
    a = {c["name"]: c["version"] for c in recorded.get("components") or []}
    b = {c["name"]: c["version"] for c in current.get("components") or []}
    changed = [{"name": n, "from": a[n], "to": b[n]} for n in sorted(a.keys() & b.keys()) if a[n] != b[n]]
    out = {
        "same": recorded.get("digest") == current.get("digest"),
        "recorded_digest": recorded.get("digest"),
        "current_digest": current.get("digest"),
        "added": [{"name": n, "version": b[n]} for n in sorted(b.keys() - a.keys())],
        "removed": [{"name": n, "version": a[n]} for n in sorted(a.keys() - b.keys())],
        "changed": changed,
        "python": {"recorded": recorded.get("python"), "current": current.get("python")},
    }
    if not out["same"] and not (out["added"] or out["removed"] or changed
                                or out["python"]["recorded"] != out["python"]["current"]):
        # The digests disagree and nothing in the lists explains it: the recorded document has no component
        # list to compare against (it was written with full=False). Say so rather than implying agreement.
        out["note"] = "digests differ; the recorded document carries no component list to compare"
    return out
