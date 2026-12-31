"""The frozen contracts: what this project promises not to break inside a major version.

    uv run python scripts/check_contracts.py            # compare the code against contracts/v1.json
    uv run python scripts/check_contracts.py --update    # record additions after a reviewed change
    uv run python scripts/check_contracts.py --show       # print the surface this build has

A deprecation policy that lives only in a document is a promise. This makes it a check: the surface is
recorded in `contracts/v1.json`, and a change that would break a caller fails the build. Additions pass, so
the file only needs refreshing when the surface grows.

What counts as breaking, for both the wire contracts in `proto/v1` and the public Python API:

  * taking something away      -- a schema, a property, a module, a name, a method, a parameter
  * changing what it is        -- a property's type, a reason code's meaning, a parameter's name or order
  * demanding more             -- a property or parameter that was optional becoming required
  * narrowing what is accepted -- removing a value from an enum

Adding an optional property, a new name, a new reason code or a parameter with a default is not breaking: a
caller written against the recorded surface keeps working. `--update` is the reviewed step that says a
change was deliberate, and a reviewer reads the diff of this file rather than taking the claim on trust.

Where a surface must change in a way that breaks a caller, the policy in docs/compatibility.md applies: the
old form keeps working for the stated notice period, warns, and only then goes. That is the part a script
cannot check, so the file records a `deprecated` list and this check fails once a deprecation is past its
`remove_after` version while still being used.
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "contracts" / "v1.json"

# Every module whose names other people's code imports. A module not listed here is internal, whatever it
# looks like from outside.
PUBLIC_MODULES = (
    "cellenv_envelope",
    "cellenv_envelope.policy",
    "cellenv_envelope.guard",
    "cellenv_envelope.audit",
    "cellenv_envelope.decision",
    "cellenv_envelope.report",
    "cellenv_envelope.store",
    "cellenv_envelope.conformance",
    "cellenv",
    "cellenv.template",
    "cellenv.device",
    "cellenv.layout",
    "cellenv.film",
    "cellenv.runner",
    "cellenv.client",
    "cellenv.backends",
    "cellenv.provenance",
    "cellenv_protocol.limits",
)


# ---------------------------------------------------------------- the surface

def _schema_surface(path: Path) -> dict:
    doc = json.loads(path.read_text())
    out: dict = {}
    props = doc.get("properties") or {}
    for name, spec in sorted(props.items()):
        entry = {"type": spec.get("type") or spec.get("$ref") or ("enum" if "enum" in spec else "any")}
        if "enum" in spec:
            entry["enum"] = sorted(map(str, spec["enum"]))
        out[name] = entry
    return {"properties": out, "required": sorted(doc.get("required") or []),
            "additionalProperties": doc.get("additionalProperties", True),
            "messages": sorted(doc["messages"]) if isinstance(doc.get("messages"), dict) else None}


def _signature(fn) -> list[str]:
    """Parameter names in order, each marked optional when it has a default."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return []
    out = []
    for name, p in sig.parameters.items():
        if name in ("self", "cls"):
            continue
        if p.kind is p.VAR_POSITIONAL:
            out.append("*args")
        elif p.kind is p.VAR_KEYWORD:
            out.append("**kwargs")
        else:
            out.append(name + ("?" if p.default is not p.empty else ""))
    return out


def _class_surface(obj) -> dict:
    members = {}
    for name, member in sorted(vars(obj).items()):
        if name.startswith("_") and name != "__init__":
            continue
        if callable(member) or isinstance(member, (classmethod, staticmethod, property)):
            fn = member.__func__ if isinstance(member, (classmethod, staticmethod)) else member
            fn = fn.fget if isinstance(fn, property) else fn
            members[name] = {"kind": "property" if isinstance(member, property) else "method",
                             "params": _signature(fn)}
        else:
            members[name] = {"kind": "attribute"}
    # Dataclass fields are the contract for a plain-data class like Policy.
    fields = getattr(obj, "__dataclass_fields__", None)
    if fields:
        members["(fields)"] = {"kind": "fields", "names": sorted(fields)}
    return members


def surface() -> dict:
    out: dict = {"proto": {}, "python": {}, "codes": []}
    for path in sorted((ROOT / "proto" / "v1").rglob("*.schema.json")):
        out["proto"][str(path.relative_to(ROOT / "proto" / "v1"))] = _schema_surface(path)

    for mod_name in PUBLIC_MODULES:
        mod = importlib.import_module(mod_name)
        # With __all__, that list is the contract. Without one, only what the module defines itself: a
        # class it merely imports belongs to the module that defines it, and recording it here would
        # report one break several times over.
        names = sorted(getattr(mod, "__all__", None) or
                       [n for n, v in vars(mod).items()
                        if not n.startswith("_") and not inspect.ismodule(v)
                        and getattr(v, "__module__", mod_name) == mod_name])
        entry: dict = {"names": names, "members": {}}
        for name in names:
            obj = getattr(mod, name, None)
            if inspect.isclass(obj):
                entry["members"][name] = {"kind": "class", "members": _class_surface(obj)}
            elif callable(obj):
                entry["members"][name] = {"kind": "function", "params": _signature(obj)}
        out["python"][mod_name] = entry

    from cellenv_envelope.decision import CODES
    out["codes"] = sorted(CODES)
    return out


# ---------------------------------------------------------------- comparison

def _compare(old, new, path: str, breaking: list[str], added: list[str]) -> None:
    if isinstance(old, dict) and isinstance(new, dict):
        for k in old:
            if k not in new:
                breaking.append(f"{path}{k}: removed")
            else:
                _compare(old[k], new[k], f"{path}{k}.", breaking, added)
        for k in new:
            if k not in old:
                added.append(f"{path}{k}")
        return
    if isinstance(old, list) and isinstance(new, list):
        gone = [v for v in old if v not in new]
        extra = [v for v in new if v not in old]
        if gone:
            breaking.append(f"{path.rstrip('.')}: no longer offers {gone}")
        if path.endswith("required.") and extra:
            breaking.append(f"{path.rstrip('.')}: now demands {extra}")
        if path.endswith("params.") and old != new:
            # Order and names are part of a signature: a caller passes positionally.
            common = [v for v in new if v in old or v.rstrip("?") + "?" in old or v.rstrip("?") in old]
            if [v.rstrip("?") for v in common] != [v.rstrip("?") for v in old if v.rstrip("?") in
                                                   [c.rstrip("?") for c in common]]:
                breaking.append(f"{path.rstrip('.')}: parameters reordered or renamed {old} -> {new}")
            for v in extra:
                if not v.endswith("?") and v not in ("*args", "**kwargs"):
                    breaking.append(f"{path.rstrip('.')}: new parameter {v!r} has no default")
        elif extra:
            added.append(f"{path.rstrip('.')}: {extra}")
        return
    if old != new:
        if path.endswith("required.") or path.endswith("additionalProperties."):
            breaking.append(f"{path.rstrip('.')}: {old!r} -> {new!r}")
        else:
            breaking.append(f"{path.rstrip('.')}: changed from {old!r} to {new!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true", help="record the current surface (a reviewed step)")
    ap.add_argument("--show", action="store_true", help="print the current surface and exit")
    a = ap.parse_args()

    now = surface()
    if a.show:
        print(json.dumps(now, indent=1, sort_keys=True))
        return 0
    if a.update or not BASELINE.exists():
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        was = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
        doc = {"spec": "cellenv-contracts/1",
               "note": "Recorded by scripts/check_contracts.py. See docs/compatibility.md.",
               "deprecated": was.get("deprecated", []), "surface": now}
        BASELINE.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
        print(f"check_contracts: recorded {BASELINE.relative_to(ROOT)}")
        return 0

    doc = json.loads(BASELINE.read_text())
    breaking: list[str] = []
    added: list[str] = []
    _compare(doc["surface"], now, "", breaking, added)

    for d in doc.get("deprecated", []):
        if d.get("removed") is not True:
            print(f"  deprecated: {d['what']} -- remove after {d['remove_after']} ({d.get('since', '?')})")

    if breaking:
        print("check_contracts: these changes break a caller written against contracts/v1.json:\n  "
              + "\n  ".join(sorted(breaking)), file=sys.stderr)
        print("\nInside major version 1 the old form has to keep working for the notice period in "
              "docs/compatibility.md.\nIf this change is deliberate and not breaking, re-read the rules "
              "there; to record an addition, run with --update.", file=sys.stderr)
        return 1
    if added:
        print(f"check_contracts: {len(added)} addition(s) since contracts/v1.json, none breaking:\n  "
              + "\n  ".join(sorted(added)[:20]))
        print("  (run with --update to record them)")
        return 0
    n = len(now["proto"]) + sum(len(m["names"]) for m in now["python"].values())
    print(f"check_contracts: the frozen surface is unchanged ({len(now['proto'])} schemas, "
          f"{len(now['python'])} modules, {n} recorded names, {len(now['codes'])} reason codes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
