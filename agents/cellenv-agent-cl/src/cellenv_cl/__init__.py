"""cellenv Device implementation on top of the `cl` package (cl-sdk simulator or CL1 hardware)."""
from __future__ import annotations

import numpy as np

from cellenv.device import SpikeWindow
from cellenv.envelope import Pulse

try:  # provided by the CL1 at run time (or by the optional cl-sim extra off-device)
    import cl
except ImportError:  # keep the package importable for discovery without `cl`
    cl = None


def _require_cl():
    if cl is None:
        raise RuntimeError(
            "The `cl` API was not found. Run on a CL1, where it is pre-installed, "
            "or install `cellenv-cl[cl-sim]` to use Cortical Labs' simulator."
        )

TICKS_PER_SECOND = 1000  # 1 ms observation ticks


class ClDevice:
    def __init__(self, take_control: bool = True):
        _require_cl()
        self._cm = cl.open(take_control=take_control)
        self.neurons = self._cm.__enter__()
        self.fps = self.neurons.get_frames_per_second()
        self._t0 = self.neurons.timestamp()
        self.channel_count = 64
        self.is_simulated = bool(cl.is_simulator())
        self._recording = None

    def _sec(self, frames: int) -> float:
        return (frames - self._t0) / self.fps

    def now(self) -> float:
        return self._sec(self.neurons.timestamp())

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        a, w = pulse.amplitude_ua, pulse.width_us
        self.neurons.stim(cl.ChannelSet(*channels), cl.StimDesign(w, -a, w, a))
        return self.now()

    def observe(self, duration_s: float) -> SpikeWindow:
        start = self.now()
        counts = np.zeros(self.channel_count, dtype=int)
        events = []
        for tick in self.neurons.loop(ticks_per_second=TICKS_PER_SECOND, stop_after_seconds=duration_s):
            for s in tick.analysis.spikes:
                counts[s.channel] += 1
                events.append((self._sec(s.timestamp), int(s.channel)))
        return SpikeWindow(start, self.now(), counts, events)

    def start_recording(self, path: str) -> None:
        import os
        self._recording = self.neurons.record(file_location=os.path.dirname(path) or ".",
                                              file_suffix=os.path.basename(path))

    def stop_recording(self) -> str | None:
        if self._recording is None:
            return None
        self._recording.stop()
        path = str(self._recording._file_path)  # no public accessor at cl-sdk 1.0.1
        self._recording = None
        return path

    def info(self) -> dict:
        attrs = {}
        try:
            attrs = cl.get_system_attributes()
        except Exception:
            pass
        return {"backend": "cl", "simulated": self.is_simulated, "frames_per_second": self.fps,
                "system_id": attrs.get("system_id"), "chip_id": attrs.get("chip_id"),
                "cell_batch_id": attrs.get("cell_batch_id")}

    def close(self) -> None:
        if self._recording is not None:
            self.stop_recording()
        self._cm.__exit__(None, None, None)


class ClBackend:
    name = "cl"

    def __init__(self, **defaults):
        self.defaults = defaults

    def open(self, **options) -> ClDevice:
        return ClDevice(**{**self.defaults, **options})
