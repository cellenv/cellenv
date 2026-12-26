"""Many finished runs as a few tables, for an analysis that spans runs (Part B, the research track).

A result package answers questions about one run. A study asks the same question of dozens, so the data
has to arrive as rows: one per run, one per trial, one per channel of a run. `export_lake` reads result
folders -- a local `cellenv-runs/`, a lab server's `runs/`, anything that holds `manifest.json` -- and
writes `runs`, `trials` and `channels` side by side, as Parquet where pyarrow is installed and as CSV
otherwise. The same columns either way, so an analysis written against one reads the other.

Nothing is recomputed here. Every column is copied from what the run recorded, and a package whose files
no longer match its manifest is left out rather than quietly averaged in with the rest. The keys that an
analysis groups by -- culture, study, arm -- are repeated on the trial and channel rows, so the common
questions need no join at all.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

SPEC = "cellenv-lake/1"
TABLES = ("runs", "trials", "channels")
_MANIFEST = "manifest.json"
_RESULT = "cellenv_result.json"


class LakeError(ValueError):
    """The export cannot be written as asked."""


# Every column, in order, with the type an empty table is written as. A reader of one export reads the
# next one, so columns are added at the end and never taken away inside a major version of the spec.
RUN_COLUMNS: dict[str, str] = {
    "run_id": "str", "state": "str", "template": "str", "template_version": "str",
    "culture_id": "str", "study_id": "str", "arm": "str", "study_digest": "str",
    "device": "str", "device_model": "str", "simulated": "bool", "health": "float", "div_days": "float",
    "channels": "str", "channel_count": "int", "amplitude_ua": "float", "width_us": "float",
    "trials": "int", "iti_s": "float", "window_ms": "float", "baseline_s": "float",
    "started_at": "float", "ended_at": "float", "duration_s": "float",
    "total_charge_nc": "float", "delivered_charge_nc": "float", "denied": "int", "unconfirmed": "int",
    "baseline_pre_hz": "float", "baseline_post_hz": "float",
    "mean_evoked_spikes_per_trial": "float", "response_probability": "float",
    "policy_digest": "str", "audit_head": "str", "environment_digest": "str",
    "cellenv_core": "str", "server_version": "str", "agent_version": "str",
    "params_json": "str", "summary_json": "str", "source": "str",
    # Under which ethics approval the study was carried out, for a table that leaves the lab.
    "approval_authority": "str", "approval_protocol_id": "str",
}
TRIAL_COLUMNS: dict[str, str] = {
    "run_id": "str", "culture_id": "str", "study_id": "str", "arm": "str",
    "trial": "int", "t_s": "float", "spikes": "int",
}
CHANNEL_COLUMNS: dict[str, str] = {
    "run_id": "str", "culture_id": "str", "study_id": "str", "arm": "str",
    "channel": "int", "mean_spikes_per_trial": "float", "stimulated": "bool",
}
COLUMNS = {"runs": RUN_COLUMNS, "trials": TRIAL_COLUMNS, "channels": CHANNEL_COLUMNS}


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _lines(path: Path) -> Iterator[dict]:
    if not path.exists():
        return
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def matches_manifest(run: Path) -> str | None:
    """None when every file the manifest names is there with its recorded checksum, else what is wrong."""
    manifest = _read(run / _MANIFEST)
    if not manifest:
        return f"{_MANIFEST} is missing or unreadable"
    for f in manifest.get("files") or []:
        p = run / f["name"]
        if not p.exists():
            return f"{f['name']} is missing"
        if f.get("sha256") and hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
            return f"{f['name']} does not match its checksum"
    return None


def run_row(run: Path) -> dict:
    """One row for a run, from its manifest, result and baselines."""
    m = _read(run / _MANIFEST)
    result = _read(run / _RESULT)
    summary = result.get("summary") or {}
    params = m.get("params") or {}
    safety = m.get("safety") or {}
    device = m.get("device") or {}
    prov = m.get("provenance") or {}
    study = prov.get("study") or {}
    culture = prov.get("culture") or {}
    env = m.get("environment") or {}
    channels = params.get("channels") or []
    started, ended = _num(m.get("started_at")), _num(m.get("ended_at"))
    row = {
        "run_id": m.get("job_id") or run.name,
        "state": m.get("state") or result.get("state"),
        "template": (m.get("template") or {}).get("id"),
        "template_version": (m.get("template") or {}).get("version"),
        "culture_id": culture.get("id") or safety.get("culture"),
        "study_id": study.get("id"), "arm": study.get("arm"), "study_digest": study.get("digest"),
        "device": (prov.get("device") or {}).get("name") or device.get("backend"),
        "device_model": device.get("model"),
        "simulated": bool(m.get("simulated", device.get("simulated", False))),
        "health": _num(safety.get("health")), "div_days": _num(culture.get("div_days")),
        "channels": ",".join(str(c) for c in channels), "channel_count": len(channels),
        "amplitude_ua": _num(params.get("amplitude_ua")), "width_us": _num(params.get("width_us")),
        "trials": params.get("trials") if isinstance(params.get("trials"), int) else None,
        "iti_s": _num(params.get("iti_s")), "window_ms": _num(params.get("window_ms")),
        "baseline_s": _num(params.get("baseline_s")),
        "started_at": started, "ended_at": ended,
        "duration_s": round(ended - started, 6) if started and ended else None,
        "total_charge_nc": _num(m.get("total_charge_nc")),
        "delivered_charge_nc": _num(safety.get("delivered_charge_nc")),
        "denied": safety.get("denied"), "unconfirmed": safety.get("unconfirmed"),
        "baseline_pre_hz": _num(_read(run / "baseline_pre.json").get("mean_rate_hz")),
        "baseline_post_hz": _num(_read(run / "baseline_post.json").get("mean_rate_hz")),
        "mean_evoked_spikes_per_trial": _num(summary.get("mean_evoked_spikes_per_trial")),
        "response_probability": _num(summary.get("response_probability")),
        "policy_digest": (safety.get("policy") or {}).get("digest"),
        "audit_head": safety.get("audit_head"), "environment_digest": env.get("digest"),
        "cellenv_core": m.get("cellenv_core"), "server_version": prov.get("server_version"),
        "agent_version": (prov.get("device") or {}).get("agent_version"),
        "params_json": json.dumps(params, sort_keys=True, separators=(",", ":")),
        "summary_json": json.dumps(summary, sort_keys=True, separators=(",", ":")),
        "source": str(run),
    }
    return {k: row.get(k) for k in RUN_COLUMNS}


def _keys(row: dict) -> dict:
    return {k: row[k] for k in ("run_id", "culture_id", "study_id", "arm")}


def trial_rows(run: Path, row: dict) -> list[dict]:
    """One row per trial, in the order the template emitted them."""
    keys, out = _keys(row), []
    for i, ev in enumerate(e for e in _lines(run / "events.jsonl") if e.get("kind") == "trial"):
        out.append({**keys, "trial": ev.get("i", i), "t_s": _num(ev.get("t_s")),
                    "spikes": ev.get("spikes") if isinstance(ev.get("spikes"), int) else None})
    return out


def channel_rows(run: Path, row: dict) -> list[dict]:
    """One row per channel of a run, from the template's per-channel mean, marking the ones stimulated."""
    summary = json.loads(row["summary_json"])
    means = summary.get("mean_per_channel")
    if not isinstance(means, list):
        return []
    keys = _keys(row)
    stim = {int(c) for c in (row["channels"].split(",") if row["channels"] else [])}
    return [{**keys, "channel": i, "mean_spikes_per_trial": _num(v), "stimulated": i in stim}
            for i, v in enumerate(means)]


def find_runs(roots: Iterable[str | Path]) -> list[Path]:
    """Result folders under the given paths: a folder holding a manifest is one, and so is each such
    folder one level down, which is what a runs folder looks like."""
    found: list[Path] = []
    for root in roots:
        p = Path(root)
        if (p / _MANIFEST).exists():
            found.append(p)
        elif p.is_dir():
            found += sorted(c for c in p.iterdir() if (c / _MANIFEST).exists())
    seen, out = set(), []
    for p in found:
        key = p.resolve()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def export_lake(roots: Iterable[str | Path], dest: str | Path, fmt: str = "parquet",
                verify: bool = True, extra: dict[str, dict] | None = None) -> dict:
    """Write `runs`, `trials` and `channels` into folder `dest`, and `lake.json` beside them with what
    went in and what was left out. Returns that same record.

    `extra` fills columns from outside the result package, keyed by run id: a lab server knows a run's
    study, arm and culture from its own records, where a package on its own has only what it recorded."""
    if fmt not in ("parquet", "csv"):
        raise LakeError(f"format has to be parquet or csv, not {fmt!r}")
    writer = _parquet if fmt == "parquet" else _csv
    runs = find_runs(roots)
    if not runs:
        raise LakeError(f"no result package under {', '.join(str(r) for r in roots)}")
    rows: dict[str, list[dict]] = {t: [] for t in TABLES}
    skipped = []
    for run in runs:
        problem = matches_manifest(run) if verify else None
        if problem:
            skipped.append({"run": str(run), "why": problem})
            continue
        row = run_row(run)
        for key, value in (extra or {}).get(row["run_id"], {}).items():
            if key in RUN_COLUMNS and value is not None:
                row[key] = value
        rows["runs"].append(row)
        rows["trials"] += trial_rows(run, row)
        rows["channels"] += channel_rows(run, row)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    written = {t: writer(dest / f"{t}.{fmt}", COLUMNS[t], rows[t]) for t in TABLES}
    record = {"spec": SPEC, "format": fmt, "tables": written, "runs": len(rows["runs"]),
              "studies": sorted({r["study_id"] for r in rows["runs"] if r["study_id"]}),
              "cultures": sorted({r["culture_id"] for r in rows["runs"] if r["culture_id"]}),
              "run_ids": [r["run_id"] for r in rows["runs"]], "skipped": skipped}
    (dest / "lake.json").write_text(json.dumps(record, indent=1) + "\n")
    return record


# ---------- writers ----------

def _csv(path: Path, columns: dict[str, str], rows: list[dict]) -> dict:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(columns), extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})
    return {"file": path.name, "rows": len(rows)}


def _parquet(path: Path, columns: dict[str, str], rows: list[dict]) -> dict:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        raise LakeError("writing Parquet needs pyarrow: pip install 'cellenv[lake]', "
                        "or export the same columns as CSV with --format csv") from None
    types = {"str": pa.string(), "float": pa.float64(), "int": pa.int64(), "bool": pa.bool_()}
    schema = pa.schema([(name, types[kind]) for name, kind in columns.items()])
    table = pa.table({name: pa.array([r.get(name) for r in rows], type=types[kind])
                      for name, kind in columns.items()}, schema=schema)
    pq.write_table(table, path, compression="zstd")
    return {"file": path.name, "rows": len(rows)}
