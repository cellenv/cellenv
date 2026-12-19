"""Build the `sim-runs` dataset: every built-in template on the simulator over a grid of parameters and seeds.

    uv run python hf/dataset/generate.py            # writes hf/out/dataset/
    uv run python hf/dataset/generate.py --check    # builds twice, fails if the bytes differ

Deterministic: same Cellenv version and seeds give the same files. Simulated data, not from living cells.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import shutil
import sys
import tempfile
from pathlib import Path

import cellenv
from cellenv import LocalRunner, load_backend
from cellenv.templates import get

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "hf" / "out" / "dataset"
SEEDS = range(8)

GRID = {
    "baseline": [{"duration_s": d} for d in (10, 30)],
    "stim_response": [
        {"channels": ch, "amplitude_ua": a, "trials": 30, "iti_s": 0.5, "baseline_s": 5}
        for ch, a in itertools.product([[27], [27, 28], [10, 11, 12, 13]], [0.5, 1.5, 2.5])
    ],
    "reservoir_features": [
        {"inputs": [[1, 0, 0, 1], [0, 1, 1, 0], [1, 1, 0, 0], [0, 0, 1, 1]], "input_channels": [20, 21, 22, 23],
         "encoding": enc, "baseline_s": 2}
        for enc in ("spatial", "rate")
    ],
    "activity_clamp": [
        {"channels": [27, 28], "sense_channels": [27, 28, 29, 30], "target_spikes": t, "window_ms": 100,
         "duration_s": 20.0, "max_pulses": 150, "amplitude_ua": 1.5, "baseline_s": 2}
        for t in (2, 5)
    ],
}

# activity_clamp reports one row per control window (i, spikes, pulses), not per stimulus trial, so it gets
# its own file rather than widening the trials table with columns that mean nothing for the other templates.
CONTROL_TEMPLATES = ("activity_clamp",)


def _round(x):
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, list):
        return [_round(v) for v in x]
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    return x


def build(out: Path) -> dict:
    shutil.rmtree(out, ignore_errors=True)
    (out / "data").mkdir(parents=True)
    runs, trials, control = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for tid, configs in GRID.items():
            tpl = get(tid)
            for ci, params in enumerate(configs):
                for seed in SEEDS:
                    runner = LocalRunner(load_backend("sim"), tmp, device_options={"seed": seed})
                    job = runner.submit(tpl, **params)
                    job = runner.run_all()[0] if job.state.value != "REJECTED" else job
                    run_id = f"{tid}-c{ci:02d}-s{seed}"
                    events = []
                    if job.output_dir:
                        events = [json.loads(line) for line in (Path(job.output_dir) / "events.jsonl").read_text().splitlines()]
                    runs.append({"run_id": run_id, "template": tid, "template_version": tpl.version, "config": ci,
                                 "seed": seed, "params": json.dumps(params, sort_keys=True), "state": job.state.value,
                                 "summary": json.dumps(_round(job.summary), sort_keys=True), "simulated": True})
                    rows = [{"run_id": run_id, **{k: (json.dumps(v) if isinstance(v, (list, dict)) else v)
                                                  for k, v in _round(e).items()}}
                            for e in events if e["kind"] == "trial"]
                    (control if tid in CONTROL_TEMPLATES else trials).extend(rows)
    for name, rows in (("runs", runs), ("trials", trials), ("control", control)):
        with open(out / "data" / f"{name}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    files = sorted((out / "data").iterdir())
    stats = {"cellenv": cellenv.__version__, "simulator": "cellenv-poisson-grid/1", "runs": len(runs),
             "trials": len(trials), "control_windows": len(control), "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (out / "stats.json").write_text(json.dumps(stats, indent=1) + "\n")
    shutil.copy(Path(__file__).with_name("README.md"), out / "README.md")
    return stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="build twice and compare")
    a = ap.parse_args()
    stats = build(OUT)
    print(json.dumps({k: v for k, v in stats.items() if k != "files"}))
    if a.check:
        with tempfile.TemporaryDirectory() as tmp:
            again = build(Path(tmp) / "dataset")
        if again["files"] != stats["files"]:
            print("generate: not deterministic", file=sys.stderr)
            return 1
        print("generate: deterministic")
    return 0


if __name__ == "__main__":
    sys.exit(main())
