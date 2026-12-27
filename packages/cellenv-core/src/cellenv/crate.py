"""A finished run as an RO-Crate: a copy of its result package with one more file, `ro-crate-metadata.json`, that
says what everything is in terms data repositories and other tools read (https://w3id.org/ro/crate/1.3 and its
Process Run Crate profile).

The run itself is only read. Its files are compared with the manifest first, and a package that no longer
matches is not exported: the crate would state checksums and an audit head that do not hold."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from .envelope import verify_chain
from .terms import CULTURE_FIELDS, address, terms

SPEC, PROFILE = "https://w3id.org/ro/crate/1.3", "https://w3id.org/ro/wfrun/process/0.6"
METADATA = "ro-crate-metadata.json"
_REPO = "https://github.com/cellenv/cellenv"
_MANIFEST = "manifest.json"
_FILES = {
    _MANIFEST: "The run: template, parameters, device, times, safety totals, and the checksum of every other file",
    "cellenv_result.json": "How the run ended and the template's summary of what it measured",
    "audit.jsonl": "Every admitted, delivered, failed and denied pulse, as a hash chain",
    "stim_ledger.jsonl": "The admitted pulses",
    "events.jsonl": "Events the template emitted while it ran",
    "policy.json": "The numeric limits in force for the run",
    "environment.json": "The software the run was carried out with",
    "baseline_pre.json": "Activity before the run",
    "baseline_post.json": "Activity after the run",
}
_MEDIA = {".json": "application/json", ".jsonl": "application/jsonl", ".csv": "text/csv", ".h5": "application/x-hdf5"}
_ORCID = re.compile(r"(.+?)\s*\((?:https://orcid\.org/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])\)")


class PackageError(ValueError):
    """The result package is not what its manifest says, so it is not exported."""


def export_crate(run: str | Path, dest: str | Path, license: str | None = None, authors: list[str] | None = None) -> Path:
    """Write the run in folder `run` to `dest`: a zip archive if the name ends in .zip, else a folder. It must not
    exist yet. `license` is the address of a licence; `authors` are names, each optionally with an ORCID iD:
    "Ada Lovelace (0000-0002-1825-0097)"."""
    run, dest = Path(run), Path(dest)
    if dest.exists():
        raise FileExistsError(f"{dest} already exists")
    if license is not None and not re.fullmatch(r"https?://\S+", license):
        raise ValueError(f"license: expected an address such as https://spdx.org/licenses/CC-BY-4.0, got {license!r}")
    people = [_person(a) for a in authors or []]
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Built beside its destination and moved there whole, so a failed export leaves nothing that looks finished.
    work = Path(tempfile.mkdtemp(prefix=".cellenv-export-", dir=dest.parent))
    try:
        crate = work / "crate"
        crate.mkdir()
        # Copied first and checked after, so what is checked is what is in the crate.
        manifest = _copy(run, crate)
        doc = _describe(crate, manifest, license, people)
        (crate / METADATA).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        built = crate
        if dest.suffix == ".zip":
            built = work / "crate.zip"
            with zipfile.ZipFile(built, "w", zipfile.ZIP_DEFLATED) as z:
                for p in sorted(crate.iterdir()):
                    z.write(p, p.name)
        os.rename(built, dest)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return dest


def _copy(run: Path, crate: Path) -> dict:
    try:
        raw = (run / _MANIFEST).read_bytes()
        manifest = json.loads(raw)
    except FileNotFoundError:
        raise PackageError(f"{run} has no {_MANIFEST}: the run has not finished") from None
    except ValueError as e:
        raise PackageError(f"{_MANIFEST} is not valid JSON: {e}") from None
    if not isinstance(manifest, dict) or manifest.get("format") != "cellenv-result/1":
        raise PackageError(f"{run} is not a cellenv-result/1 package")
    (crate / _MANIFEST).write_bytes(raw)
    for f in manifest["files"]:
        name = f["name"]
        # A package can come from someone else. Its manifest names files in its own folder and nothing else.
        if name in ("", ".", "..", _MANIFEST, METADATA) or re.search(r"[/\\:]", name) or (run / name).is_symlink():
            raise PackageError(f"the manifest lists {name!r}, which is not a file of the package")
        try:
            shutil.copyfile(run / name, crate / name)
        except FileNotFoundError:
            raise PackageError(f"{name} is in the manifest and missing from the folder") from None
        with open(crate / name, "rb") as copied:
            if hashlib.file_digest(copied, "sha256").hexdigest() != f["sha256"]:
                raise PackageError(f"{name} is not the file the manifest describes: its checksum differs")
    audit = crate / "audit.jsonl"
    if audit.is_file():
        entries = [json.loads(line) for line in audit.read_text().splitlines() if line.strip()]
        bad = verify_chain(entries, head=manifest["safety"].get("audit_head"))
        if bad is not None:
            raise PackageError(f"the audit chain is broken at entry {bad}")
    return manifest


def _describe(crate: Path, m: dict, license: str | None, people: list[dict]) -> dict:
    tpl, job, simulated = m["template"], m["job_id"], bool(m.get("simulated"))
    # Whatever adapter wrote this manifest decided what `device` is, and some answer with a line of text
    # or with nothing. A package made to be shared must still be readable from such a run.
    dev = m["device"] if isinstance(m.get("device"), dict) else {}
    kind = "simulated run" if simulated else "run"
    name = f"{tpl['id']}, {kind} {job}"
    what = ("Simulated: no living culture was involved. " if simulated else "") + \
        f"Cellenv ran the template {tpl['id']}@{tpl['version']} on {dev.get('backend')}. It ended {m['state']}."

    files = [_file(crate / _MANIFEST)] + [_file(crate / f["name"], f["sha256"]) for f in m["files"]]
    given = [_value(f"#param-{k}", k, v) for k, v in m["params"].items()]
    measured = [_field(m, path) for path in ("total_charge_nc", "safety.delivered_charge_nc", "safety.denied",
                                             "safety.failed", "safety.unconfirmed")]
    measured = [x for x in measured if x]
    health = _field(m, "safety.health")
    defined = _defined([*measured, *([health] if health else [])])
    simulation = _value("#simulated", "simulated", simulated)
    culture = _culture(m)
    device = {"@id": "#device", "@type": "IndividualProduct",
              "name": " ".join(str(dev[k]) for k in ("backend", "model") if dev.get(k)) or "unnamed device",
              "description": "The simulator the template ran on" if simulated else "The device the template ran on"}
    core = {"@id": f"{_REPO}#cellenv-{m['cellenv_core']}", "@type": "SoftwareApplication", "name": "cellenv",
            "version": m["cellenv_core"], "url": _REPO}
    template = {"@id": f"#template-{quote(tpl['id'])}", "@type": "CreativeWork", "name": tpl["id"],
                "version": tpl["version"], "description": "The experiment template: the protocol cellenv carried out"}
    # Who ran it is not in a local result, and an author of the dataset is not necessarily that person, so the
    # action names no agent.
    action = {"@id": f"#run-{job}", "@type": "CreateAction", "name": name, "description": what,
              "startTime": _time(m["started_at"]), "endTime": _time(m["ended_at"]),
              "instrument": _ref(core),
              "object": [_ref(x) for x in (template, *given, *([health] if health else []))],
              "result": [_ref(x) for x in (*files, *measured)],
              "actionStatus": "http://schema.org/" + ("CompletedActionStatus" if m["state"] == "COMPLETED"
                                                      else "FailedActionStatus")}
    if m["state"] != "COMPLETED":
        result = crate / "cellenv_result.json"
        error = json.loads(result.read_text()).get("error") if result.is_file() else None
        action["error"] = error or m["state"]
    # The specification requires a licence, and only the people whose data it is can give one.
    rights = {"@id": license or "#no-licence", "@type": "CreativeWork",
              "name": license.rstrip("/").rsplit("/", 1)[-1] if license else "No licence stated",
              "description": "The licence of this data" if license else
              "Nobody has stated a licence for this data. Ask its owner before reusing it."}
    root = {"@id": "./", "@type": "Dataset", "name": name, "description": what,
            "identifier": job, "datePublished": _time(dt.datetime.now(dt.UTC).timestamp()),
            "conformsTo": {"@id": PROFILE}, "hasPart": [_ref(f) for f in files], "mentions": [_ref(x) for x in (action, device, *defined)],
            "variableMeasured": [_ref(x) for x in measured], "additionalProperty": _ref(simulation),
            "license": _ref(rights)}
    if culture:
        root["about"] = _ref(culture[0])
    if people:
        root["author"] = [_ref(p) for p in people]
    graph = [
        {"@id": METADATA, "@type": "CreativeWork", "conformsTo": {"@id": SPEC}, "about": {"@id": "./"}},
        root,
        {"@id": PROFILE, "@type": ["CreativeWork", "Profile"], "name": "Process Run Crate", "version": PROFILE.rsplit("/", 1)[1]},
        action, template, core, device, *culture, *files, *given, *([health] if health else []), *measured,
        *defined, simulation, rights, *people]
    for entity in graph:                # one reference is written as itself, not as a list of one
        for key, value in entity.items():
            if isinstance(value, list) and len(value) == 1:
                entity[key] = value[0]
    return {"@context": SPEC + "/context", "@graph": graph}


def _ref(entity: dict) -> dict:
    return {"@id": entity["@id"]}


def _time(seconds: float) -> str:
    return dt.datetime.fromtimestamp(seconds, dt.UTC).isoformat(timespec="milliseconds")


def _file(path: Path, sha256: str | None = None) -> dict:
    out = {"@id": quote(path.name), "@type": "File", "name": path.name, "contentSize": str(path.stat().st_size)}
    if path.name in _FILES:
        out["description"] = _FILES[path.name]
    if path.suffix in _MEDIA:
        out["encodingFormat"] = _MEDIA[path.suffix]
    if sha256:
        out["sha256"] = sha256
    return out


def _value(ident: str, name: str, value) -> dict:
    """JSON-LD has no place for a nested list, an object or a NaN as a value, so those are kept as JSON text."""
    if not isinstance(value, (str, int, float)) or (isinstance(value, float) and not math.isfinite(value)):
        value = json.dumps(value)
    return {"@id": ident, "@type": "PropertyValue", "name": name, "value": value}


def _field(m: dict, path: str) -> dict | None:
    """A manifest field as a value with the meaning and the unit `terms.json` gives it."""
    node = m
    for key in path.split("."):
        node = node.get(key) if isinstance(node, dict) else None
    if node is None:                    # not in a result written by an earlier version
        return None
    t = terms()
    f = t["fields"][_MANIFEST][path]
    out = _value(f"#{path}", path, node)
    if own := t["own"].get(f.get("term")):
        out |= {"propertyID": f["term"], "description": own["definition"]}
    if "unit" in f:
        out["unitText"] = f["unit"]
        if ident := t["units"][f["unit"]]["id"]:
            out["unitCode"] = address(ident)
    return out


def _defined(values: list[dict]) -> list[dict]:
    """The terms of Cellenv's own that `values` use, defined in the crate, so it can be read without looking them up."""
    own = terms()["own"]
    used = dict.fromkeys(v["propertyID"] for v in values if v.get("propertyID") in own)
    return [{"@id": address(i), "@type": "DefinedTerm", "name": i.partition(":")[2], "termCode": i,
             "description": own[i]["definition"]} for i in used]


def _culture(m: dict) -> list[dict]:
    c = m.get("culture")
    if not c:
        return []
    dish = {"@id": "#culture", "@type": "BioChemEntity", "name": str(c.get("id")),
            "description": "The culture the run was assigned to, as the lab described it"}
    out = [dish]
    for field in CULTURE_FIELDS:
        term = c.get(field)
        if not term:
            continue
        ident = term.get("id")
        entity = {"@id": address(ident) if ident else f"#{field}",
                  "@type": "Taxon" if field == "species" else "DefinedTerm", "name": term.get("name") or ident}
        if ident:
            entity["identifier" if field == "species" else "termCode"] = ident
        if field == "species":
            dish["taxonomicRange"] = _ref(entity)
        else:
            entity["description"] = field.replace("_", " ")
            dish.setdefault("additionalType", []).append(_ref(entity))
        out.append(entity)
    return out


def _person(text: str) -> dict:
    text = text.strip()
    if not text:
        raise ValueError("author: empty")
    if both := _ORCID.fullmatch(text):
        return {"@id": f"https://orcid.org/{both[2]}", "@type": "Person", "name": both[1]}
    return {"@id": "#author-" + re.sub(r"\W+", "-", text).strip("-"), "@type": "Person", "name": text}
