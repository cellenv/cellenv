"""Fit and evaluate the `sim-evoked-baseline` model on hf/out/evoked (build that first).

    uv run python hf/evoked/generate.py
    uv run --with safetensors python hf/model/train.py      # writes hf/out/model/

Poisson maximum likelihood with an identity link and non-negative weights. The kernel's size is chosen on the
validation cultures; the test cultures are read once, for the numbers in the card.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from modeling import FORMAT, EvokedModel, drive

import cellenv
from cellenv.backends.sim import DT, GRID, SimDevice

ROOT = Path(__file__).resolve().parents[2]
DATA, OUT = ROOT / "hf" / "out" / "evoked", ROOT / "hf" / "out" / "model"
RADII = (0, 1, 2, 3)
LABELS = {"all": "all test trials", "one_channel": "one channel", "apart": "several channels, responses apart",
          "overlapping": "several channels, responses overlapping"}


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def load(split: str, data: Path = DATA) -> list[dict]:
    """One entry per condition: its stimulus, its culture and the (trials, electrodes) counts."""
    cultures = {c["culture"]: c for c in _lines(data / "data" / "cultures.jsonl")}
    out: dict[tuple, dict] = {}
    for r in _lines(data / "data" / f"{split}.jsonl"):
        c = out.setdefault((r["culture"], r["condition"]), {**r, **cultures[r["culture"]], "y": []})
        c["y"].append(r["counts"])
    return [{**c, "y": np.array(c["y"])} for c in out.values()]


def fit(conds: list[dict], radius: int, max_iter: int = 50_000, gap: float = 1e-2) -> tuple[np.ndarray, np.ndarray]:
    """(baseline, kernel). Expectation-maximisation: every step keeps the weights non-negative and cannot lower
    the likelihood. Trials of one condition share a mean, so their sum is all the fit needs. It stops when the
    log-likelihood is provably within `gap` of the maximum (the function is concave)."""
    X, y = [], []
    for c in conds:
        n, win = len(c["y"]), c["window_ms"] / 1000
        base = np.asarray(c["baseline_hz"])[:, None]
        X.append(n * np.hstack([win * base, np.full_like(base, win),
                                drive(c["channels"], c["amplitude_ua"], c["width_us"], GRID, radius)]))
        y.append(c["y"].sum(axis=0))
    X, y = np.vstack(X), np.concatenate(y).astype(float)
    total = X.sum(axis=0)
    w = np.full(X.shape[1], y.sum() / total.sum())
    for _ in range(max_iter):
        ratio = (X.T @ (y / (X @ w))) / total
        w = w * ratio
        if y.sum() * (ratio.max() - 1) < gap:
            side = 2 * radius + 1
            return w[:2], w[2:].reshape(side, side)
    sys.exit(f"train: no convergence with radius {radius}")


def make(baseline: np.ndarray, kernel: np.ndarray, radius: int, window_ms: int) -> EvokedModel:
    config = {"format": FORMAT, "grid": GRID, "radius": radius, "window_ms": window_ms}
    return EvokedModel(config, np.round(kernel, 5).astype(np.float32), np.round(baseline, 5).astype(np.float32))


def loglik(y: np.ndarray, mu: np.ndarray) -> float:
    """Poisson log-likelihood without the term that depends on the counts alone."""
    return float((y * np.log(mu) - mu).sum())


def predict(model: EvokedModel, c: dict) -> np.ndarray:
    return model.predict(c["baseline_hz"], c["channels"], c["amplitude_ua"], c["width_us"])


def truth(c: dict) -> np.ndarray:
    """The simulator's own expected counts: the best any model can do."""
    dev = SimDevice(seed=c["culture"])
    peak = dev._neighbour_weights(c["channels"]) * dev.gain * c["amplitude_ua"] * c["width_us"] / 200
    n = round(c["window_ms"] / 1000 / DT)
    return DT * (n * dev.base + np.exp(-DT * np.arange(n) / dev.tau).sum() * peak)


def group(c: dict) -> str:
    """Responses overlap when two stimulated electrodes touch or share a neighbour."""
    if len(c["channels"]) == 1:
        return "one_channel"
    at = [divmod(ch, GRID) for ch in c["channels"]]
    near = any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 2 for i, a in enumerate(at) for b in at[:i])
    return "overlapping" if near else "apart"


def evaluate(model: EvokedModel, conds: list[dict]) -> dict:
    """`share_of_ceiling`: 0 is a model that ignores the pulse, 1 is the simulator's own rates. `rmse` compares
    the predicted counts with the simulator's expected ones, `rmse_no_pulse` does so for ignoring the pulse."""
    rows = []
    for c in conds:
        rest = np.clip(np.asarray(c["baseline_hz"]) * c["window_ms"] / 1000, 1e-3, None)   # log(0) on a silent electrode
        mu, best = predict(model, c), truth(c)
        rows.append((group(c), len(c["y"]), *(loglik(c["y"], m) for m in (rest, mu, best)),
                     ((mu - best) ** 2).mean(), ((rest - best) ** 2).mean()))
    out = {}
    for name in LABELS:
        g = [r for r in rows if name in ("all", r[0])]
        null, mine, best = (sum(r[k] for r in g) for k in (2, 3, 4))
        out[name] = {"trials": sum(r[1] for r in g), "share_of_ceiling": round((mine - null) / (best - null), 3),
                     "rmse": round(float(np.sqrt(np.mean([r[5] for r in g]))), 3),
                     "rmse_no_pulse": round(float(np.sqrt(np.mean([r[6] for r in g]))), 3)}
    return out


def main() -> int:
    from safetensors.numpy import save_file

    train, val = load("train"), load("validation")
    window = train[0]["window_ms"]
    models = {r: make(*fit(train, r), r, window) for r in RADII}
    scores = {r: sum(loglik(c["y"], predict(m, c)) for c in val) for r, m in models.items()}
    best = max(scores, key=scores.get)
    model, metrics = models[best], evaluate(models[best], load("test"))
    stats = json.loads((DATA / "stats.json").read_text())
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    save_file({"kernel": model.kernel, "baseline": model.baseline}, str(OUT / "model.safetensors"),
              metadata={"format": FORMAT, "cellenv": cellenv.__version__})
    (OUT / "config.json").write_text(json.dumps(model.config, indent=1) + "\n")
    (OUT / "metrics.json").write_text(json.dumps(
        {"cellenv": cellenv.__version__, "dataset": "cellenv/sim-evoked", "dataset_files": stats["files"],
         "validation_loglik_by_radius": {str(r): round(s, 2) for r, s in scores.items()}, "test": metrics}, indent=1) + "\n")
    for name in ("LICENSE", "NOTICE"):
        shutil.copy(ROOT / name, OUT / name)
    here = Path(__file__).parent
    shutil.copy(here / "modeling.py", OUT / "modeling.py")
    side = 2 * best + 1
    table = "\n".join(f"| {LABELS[k]} | {m['trials']:,} | {m['share_of_ceiling']:.3f} | {m['rmse']:.3f} | {m['rmse_no_pulse']:.3f} |"
                      for k, m in metrics.items())
    kernel = "\n".join("| " + " | ".join(f"{v:.2f}" for v in row) + " |" for row in model.kernel)
    fill = {"METRICS": table, "KERNEL": "|" + " |" * side + "\n|" + " --- |" * side + "\n" + kernel, "SIDE": str(side),
            "PARAMETERS": str(side * side + 2), "SHARE": f"{metrics['all']['share_of_ceiling']:.3f}",
            "RMSE": f"{metrics['all']['rmse']:.3f}", "VERSION": cellenv.__version__}
    card = (here / "README.md").read_text()
    for key, value in fill.items():
        card = card.replace("{{" + key + "}}", value)
    (OUT / "README.md").write_text(card)
    print(json.dumps({"radius": best, "validation": scores, "test": metrics}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
