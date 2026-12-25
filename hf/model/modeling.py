"""Evoked-count model for a grid of electrodes: baseline rate plus one learned spatial kernel. NumPy only.

    from huggingface_hub import snapshot_download
    import sys; path = snapshot_download("cellenv/sim-evoked-baseline"); sys.path.insert(0, path)
    from modeling import EvokedModel
    model = EvokedModel.from_pretrained(path)
    model.predict(baseline_hz, channels=[27, 28], amplitude_ua=1.5, width_us=200)   # expected spikes per channel
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

FORMAT = "cellenv-evoked-kernel/1"


def drive(channels, amplitude_ua: float, width_us: float, grid: int, radius: int) -> np.ndarray:
    """(electrodes, kernel entries): the charge in nC delivered at each offset from each electrode."""
    side = 2 * radius + 1
    x = np.zeros((grid * grid, side * side))
    charge = amplitude_ua * width_us / 1000
    for c in channels:
        if not 0 <= c < grid * grid:
            raise ValueError(f"channel {c} is not on a {grid}x{grid} grid")
        r, q = divmod(int(c), grid)
        for dr in range(-radius, radius + 1):
            for dq in range(-radius, radius + 1):
                if 0 <= r + dr < grid and 0 <= q + dq < grid:
                    x[(r + dr) * grid + q + dq, (dr + radius) * side + dq + radius] += charge
    return x


class EvokedModel:
    def __init__(self, config: dict, kernel: np.ndarray, baseline: np.ndarray):
        if config.get("format") != FORMAT:
            raise ValueError(f"expected format {FORMAT}, got {config.get('format')!r}")
        side = 2 * config["radius"] + 1
        if kernel.shape != (side, side) or baseline.shape != (2,):
            raise ValueError(f"weights do not fit the config: kernel {kernel.shape}, baseline {baseline.shape}")
        self.config, self.kernel, self.baseline = config, kernel, baseline

    @classmethod
    def from_pretrained(cls, path) -> EvokedModel:
        from safetensors.numpy import load_file
        weights = load_file(str(Path(path) / "model.safetensors"))
        return cls(json.loads((Path(path) / "config.json").read_text()), weights["kernel"], weights["baseline"])

    def predict(self, baseline_hz, channels, amplitude_ua: float, width_us: float) -> np.ndarray:
        """Expected spikes per electrode in the `window_ms` after one pulse. `baseline_hz` is the culture's own
        spontaneous rate on each electrode, measured before stimulating."""
        grid = self.config["grid"]
        base = np.asarray(baseline_hz, dtype=float)
        if base.shape != (grid * grid,):
            raise ValueError(f"baseline_hz must have {grid * grid} values, got shape {base.shape}")
        scale, offset = self.baseline
        rest = (scale * base + offset) * self.config["window_ms"] / 1000
        return rest + drive(channels, amplitude_ua, width_us, grid, self.config["radius"]) @ self.kernel.ravel()
