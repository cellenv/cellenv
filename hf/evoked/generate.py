"""Build the `sim-evoked` dataset: single pulses on simulated cultures, split by culture for training a model.

    uv run python hf/evoked/generate.py            # writes hf/out/evoked/
    uv run python hf/evoked/generate.py --check    # builds twice, fails if the bytes differ

Every run goes through `LocalRunner` and its guard, like any other. Simulated data, not from living cells.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

import cellenv
from cellenv import LocalRunner
from cellenv.backends.sim import GRID, SimBackend, SimDevice
from cellenv.templates import get

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "hf" / "out" / "evoked"
SPLITS = {"train": range(100, 116), "validation": range(116, 120), "test": range(120, 124)}   # culture = simulator seed
CONDITIONS, TRIALS, WINDOW_MS, BASELINE_S = 16, 20, 100, 60


class CultureBackend(SimBackend):
    """One culture, fresh noise for each run. `seed` alone fixes both the culture's rates and the spike noise, so
    two runs on one seed repeat much of each other's noise and are not independent samples."""

    def open(self, noise=None, **options) -> SimDevice:
        dev = super().open(**options)
        dev.rng = np.random.default_rng(noise)
        return dev


def conditions(culture: int) -> list[dict]:
    """Random stimuli: 1 to 4 channels, half of the multi-channel ones side by side, where responses overlap."""
    rng = np.random.default_rng([culture, 1])
    out = []
    for i in range(CONDITIONS):
        n = 1 + i % 4
        if n > 1 and (i // 4) % 2:
            r, q = int(rng.integers(GRID)), int(rng.integers(GRID - n + 1))
            channels = [r * GRID + q + k for k in range(n)]
        else:
            channels = sorted(int(c) for c in rng.choice(GRID * GRID, n, replace=False))
        out.append({"channels": channels, "amplitude_ua": float(rng.integers(2, 13)) / 4,
                    "width_us": int(rng.choice([100, 160, 200, 300, 400]))})
    return out


def _run(tmp: str, template: str, culture: int, noise: int, **params):
    runner = LocalRunner(CultureBackend(), tmp, device_options={"seed": culture, "noise": [culture, 2, noise]})
    job = runner.submit(get(template), **params)
    if job.state.value != "REJECTED":
        job = runner.run_all()[0]
    if job.state.value != "COMPLETED":
        sys.exit(f"evoked: {template} on culture {culture} ended {job.state.value}: {job.error}")
    return job


def build(out: Path) -> dict:
    shutil.rmtree(out, ignore_errors=True)
    (out / "data").mkdir(parents=True)
    cultures, counts = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        for split, seeds in SPLITS.items():
            rows = []
            for culture in seeds:
                rest = _run(tmp, "baseline", culture, 0, duration_s=BASELINE_S)
                cultures.append({"culture": culture, "split": split, "baseline_s": BASELINE_S,
                                 "baseline_hz": rest.summary["per_channel_hz"],
                                 "true_rate_hz": [round(float(x), 6) for x in SimDevice(seed=culture).base]})
                for ci, stim in enumerate(conditions(culture)):
                    job = _run(tmp, "stim_response", culture, ci + 1, **stim, trials=TRIALS, iti_s=0.2,
                               window_ms=WINDOW_MS, baseline_s=0)
                    lines = (Path(job.output_dir) / "events.jsonl").read_text().splitlines()
                    trials = [e for e in map(json.loads, lines) if e["kind"] == "trial"]
                    rows += [{"culture": culture, "condition": ci, "trial": e["i"], **stim, "window_ms": WINDOW_MS,
                              "counts": e["counts"], "simulated": True} for e in trials]
            counts[split] = len(rows)
            with open(out / "data" / f"{split}.jsonl", "w") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
    with open(out / "data" / "cultures.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in cultures)
    files = sorted((out / "data").iterdir())
    stats = {"cellenv": cellenv.__version__, "simulator": "cellenv-poisson-grid/1", "cultures": len(cultures),
             "trials": counts, "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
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
            again = build(Path(tmp) / "evoked")
        if again["files"] != stats["files"]:
            print("evoked: not deterministic", file=sys.stderr)
            return 1
        print("evoked: deterministic")
    return 0


if __name__ == "__main__":
    sys.exit(main())
