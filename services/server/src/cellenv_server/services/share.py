"""What a finished run says, checked against its own records, before it is given to someone else.

A result states numbers in its manifest. The per-pulse audit log is where they come from, so each one is counted again
from the log and returned with the entries behind it. Nothing here changes the package: `cellenv.crate` exports it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cellenv_envelope import Policy, verify_chain
from cellenv_envelope.audit import GENESIS, is_signed

SAMPLE = 4      # entries returned per number; the whole log is one click away


def _is(path: Path, manifest: dict) -> bool:
    try:
        return json.loads(path.read_text()) == manifest
    except (OSError, ValueError):
        return False


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []


def _figure(key: str, unit: str, stated: Any, counted: Any, field: str, source: str, entries: list[dict]) -> dict:
    same = abs(stated - counted) < 1e-3 if isinstance(stated, (int, float)) and isinstance(counted, (int, float)) \
        else stated == counted
    return {"key": key, "unit": unit, "stated": stated, "counted": counted, "ok": same, "stated_in": field,
            "counted_from": source, "entries": len(entries),
            "sample": entries if len(entries) <= SAMPLE else entries[:SAMPLE - 1] + entries[-1:]}


def verify_run(entries: list[dict], keys: list[bytes], stated: str | None, accepted: str | None) -> int | None:
    """The seq of the first bad entry of a run's log, or None. The log must end where its manifest says, and where the
    lab's own chain says it ended when the result was accepted: a manifest can be rewritten together with the log."""
    bad = verify_chain(entries, keys if entries and is_signed(entries[0]) else None, stated)
    if bad is None and accepted and accepted != (entries[-1]["hash"] if entries else GENESIS):
        return len(entries)
    return bad


def review(run: Path, manifest: dict, audit_keys: list[bytes], accepted_head: str | None = None) -> dict:
    """The run's files and numbers, each with whether it holds. `problems` is why it must not be exported.
    `manifest` is the one the server accepted; the one in the folder is what an export copies, so it must be the same."""
    files = []
    for f in manifest["files"]:
        p = run / f["name"]
        ok = p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]
        files.append({**f, "ok": ok})
    broken = [f["name"] for f in files if not f["ok"]] + ([] if _is(run / "manifest.json", manifest) else ["manifest.json"])
    try:
        log, policy, events = _lines(run / "audit.jsonl"), None, _lines(run / "events.jsonl")
        if (run / "policy.json").is_file():
            policy = Policy.from_dict(json.loads((run / "policy.json").read_text())).digest
    except ValueError:                  # not readable as what it should be: its checksum is wrong too, or it never was
        log, policy, events = [], None, []
        broken = broken or ["audit.jsonl"]
    safety = manifest.get("safety") or {}
    signed = bool(log) and is_signed(log[0])
    bad = verify_run(log, audit_keys, safety.get("audit_head"), accepted_head) if log else None

    of = {k: [e for e in log if e["kind"] == k] for k in ("open", "stim", "stim_delivered", "stim_failed", "deny")}
    charge = {e["seq"]: e["charge_nc"] for e in of["stim"]}
    settled = {e.get("stim_seq") for e in of["stim_delivered"] + of["stim_failed"]}
    counted = [
        ("total_charge_nc", "nC", manifest.get("total_charge_nc"), round(sum(charge.values()), 4), "total_charge_nc", of["stim"]),
        ("delivered_charge_nc", "nC", safety.get("delivered_charge_nc"),
         round(sum(charge.get(e["stim_seq"], 0.0) for e in of["stim_delivered"]), 4), "safety.delivered_charge_nc", of["stim_delivered"]),
        ("unconfirmed", "", safety.get("unconfirmed"), len(charge.keys() - settled), "safety.unconfirmed",
         [e for e in of["stim"] if e["seq"] not in settled]),
        ("failed", "", safety.get("failed"), len(of["stim_failed"]), "safety.failed", of["stim_failed"]),
        ("denied", "", safety.get("denied"), len(of["deny"]), "safety.denied", of["deny"]),
        ("health", "", safety.get("health"), of["open"][0].get("health") if of["open"] else None, "safety.health", of["open"]),
    ]
    figures = [_figure(key, unit, stated, n, field, "audit.jsonl", rows)
               for key, unit, stated, n, field, rows in counted if stated is not None and log]    # older results state fewer
    if policy is not None and (safety.get("policy") or {}).get("digest"):
        figures.append(_figure("policy_digest", "", safety["policy"]["digest"], policy, "safety.policy.digest", "policy.json", of["open"]))
    figures += _measured(run, manifest, events)

    problems = ([f"FILE_CHANGED: {name}" for name in broken]
                + ([f"AUDIT_BROKEN: entry {bad}"] if bad is not None else [])
                + [f"NUMBER_DIFFERS: {f['key']}" for f in figures if not f["ok"]])
    # What the result does not say. The export says so too, and nobody but the lab can fill it in.
    dish = manifest.get("culture") or {}
    missing = [k for k in ("species", "cell_line", "cell_type") if not dish.get(k)]
    return {"job_id": manifest["job_id"], "state": manifest["state"], "simulated": bool(manifest.get("simulated")),
            "pulses": len(of["stim"]), "figures": figures, "files": files, "problems": problems, "missing": missing,
            "chain": {"ok": bad is None, "broken_at": bad, "entries": len(log), "signed": signed,
                      "head": log[-1]["hash"] if log else None} if log else None}


LIMITS = ("max_amplitude_ua", "max_width_us", "max_channels_per_stim", "max_pulses_per_channel_per_s",
          "max_charge_per_run_nc", "max_charge_per_culture_day_nc")
MOST_PULSES = 20_000


def pulse_log(run: Path) -> dict:
    """Every pulse a run asked for, in the order the guard decided on them, and the limits in force: the run's own
    policy at the health its log opens with. `limits` is null when the policy in the folder is not the one the log
    names. A log that cannot be read is a ValueError."""
    log = _lines(run / "audit.jsonl")
    ended = {e.get("stim_seq"): e["kind"] for e in log if e["kind"] in ("stim_delivered", "stim_failed")}
    outcome = {"stim_delivered": "delivered", "stim_failed": "failed", None: "unconfirmed"}
    asked = [e for e in log if e["kind"] in ("stim", "deny")]
    opened = next((e for e in log if e["kind"] == "open"), None)
    limits = None
    if opened and (run / "policy.json").is_file():
        policy = Policy.from_dict(json.loads((run / "policy.json").read_text()))
        if policy.digest == opened["policy"]["digest"]:
            limits = {k: getattr(policy.scaled(opened["health"]), k) for k in LIMITS}
    return {"limits": limits, "total": len(asked), "pulses": [
        {"t_s": e["t_s"], "outcome": "denied" if e["kind"] == "deny" else outcome[ended.get(e["seq"])],
         "code": e.get("code"), "channels": e["channels"], "amplitude_ua": e["amplitude_ua"], "width_us": e["width_us"],
         "charge_nc": e.get("charge_nc")} for e in asked[:MOST_PULSES]]}


def _measured(run: Path, manifest: dict, events: list[dict]) -> list[dict]:
    """The two headline numbers of stim_response, from the trials it reported. Other templates state theirs in
    cellenv_result.json, whose checksum is checked, and are not worked out again here."""
    if manifest["template"]["id"] != "stim_response" or manifest["state"] != "COMPLETED":
        return []
    summary = json.loads((run / "cellenv_result.json").read_text()).get("summary") or {}
    trials = [{k: e.get(k) for k in ("kind", "i", "t_s", "spikes")} for e in events if e.get("kind") == "trial"]
    if not trials:
        return []
    spikes = [e["spikes"] for e in trials]
    return [_figure(key, unit, summary[key], round(value, 3), f"summary.{key}", "events.jsonl", trials)
            for key, unit, value in (("mean_evoked_spikes_per_trial", "", sum(spikes) / len(spikes)),
                                     ("response_probability", "", sum(s > 0 for s in spikes) / len(spikes)))
            if key in summary]
