import json
import os
from typing import Annotated

import cl
from cl import ChannelSet, StimDesign
from cl.app import BaseApplication, BaseApplicationConfig, OutputType, RunSummary
from pydantic import Field


class StimResponseConfig(BaseApplicationConfig):
    channels: Annotated[list[int], Field(min_length=1, max_length=8)]
    pulse_width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.5   # Cellenv envelope (system default limit is 9.0)
    trials: Annotated[int, Field(ge=1, le=500)] = 50
    iti_s: Annotated[float, Field(ge=0.2, le=10)] = 1.0
    window_ms: Annotated[int, Field(ge=10, le=500)] = 100
    baseline_s: Annotated[int, Field(ge=0, le=600)] = 60

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s + self.trials * self.iti_s

class StimResponseApp(BaseApplication[StimResponseConfig]):
    def run(self, config: StimResponseConfig, output_directory: str) -> RunSummary:
        design = StimDesign(config.pulse_width_us, -config.amplitude_ua, config.pulse_width_us, config.amplitude_ua)
        chans = ChannelSet(*config.channels)
        ticks_per_s = 1000 / config.window_ms
        iti_ticks = max(1, round(config.iti_s * ticks_per_s))
        counts = []  # per trial: spikes per channel in the window after stim
        with cl.open() as neurons:
            rec = neurons.record(file_location=output_directory, stop_after_seconds=config.estimate_duration_s() + 5)
            base = sum(len(t.analysis.spikes) for t in neurons.loop(ticks_per_second=1, stop_after_seconds=config.baseline_s)) if config.baseline_s else 0
            trial, armed = 0, False
            for tick in neurons.loop(ticks_per_second=ticks_per_s, stop_after_ticks=config.trials * iti_ticks):
                if armed:
                    per_ch = [0] * 64
                    for s in tick.analysis.spikes:
                        per_ch[s.channel] += 1
                    counts.append(per_ch); armed = False
                if tick.iteration % iti_ticks == 0 and trial < config.trials:
                    neurons.stim(chans, design); trial += 1; armed = True
            rec.stop()
        total = sum(sum(c) for c in counts)
        out = {"trials": len(counts), "evoked_spikes_total": total,
               "baseline_rate_hz": base / config.baseline_s if config.baseline_s else None,
               "per_trial_channel_counts": counts}
        with open(os.path.join(output_directory, "cellenv_result.json"), "w") as f:
            json.dump(out, f)
        return RunSummary(type=OutputType.TEXT, content=f"trials={len(counts)} evoked_spikes={total} sim={cl.is_simulator()}")

    @staticmethod
    def config_class():
        return StimResponseConfig
