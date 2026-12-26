"""What a device says about itself, measured and compared with what the lab declared.

`cellenv backend check` opens a device, reads its spec, measures the two timings that matter for a
closed loop -- how long a stimulus and a short observation take to come back, and how long after a
pulse the data is usable again -- and compares all of it with the lab's own declaration. A lab that
has written down 64 electrodes at 200 um and a 100 ms settling window finds out whether the device
in front of it is wired up that way, before a culture is stimulated on the strength of the belief.

Nothing here is a safety check: the envelope decides what may be delivered. This says what is there.
"""
from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .device import Device, DeviceSpec, spec_of
from .envelope import Pulse

PROBE = Pulse(width_us=200, amplitude_ua=1.0)
TOLERANCE_MS = 0.5          # a measured time this far from the declared one, or closer, agrees with it
TOLERANCE_FRACTION = 0.25   # ... and beyond that, a quarter of the declared value still agrees


@dataclass
class Measured:
    """The two timings, measured on the device that is here."""
    round_trip_ms: float | None = None
    round_trip_spread_ms: float | None = None
    settle_ms: float | None = None
    repeats: int = 0
    attempted: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"round_trip_ms": self.round_trip_ms, "round_trip_spread_ms": self.round_trip_spread_ms,
                "settle_ms": self.settle_ms, "repeats": self.repeats, "attempted": list(self.attempted),
                "notes": list(self.notes)}

    def value(self, name: str) -> tuple[float | None, bool]:
        """What was measured for `name`, and whether measuring it was even tried."""
        return getattr(self, name), name.removesuffix("_ms") in self.attempted


@dataclass
class Difference:
    """One way the device differs from what the lab declared."""
    field: str
    declared: object
    found: object
    message: str

    def as_dict(self) -> dict:
        return {"field": self.field, "declared": self.declared, "found": self.found, "message": self.message}


def _agree(declared: float, found: float) -> bool:
    return abs(found - declared) <= max(TOLERANCE_MS, TOLERANCE_FRACTION * declared)


def round_trip(device: Device, *, repeats: int = 5, channel: int | None = None,
               observe_s: float = 0.001, pulse: Pulse = PROBE) -> tuple[float | None, float | None, list[str]]:
    """Wall-clock time of one stim plus a 1 ms observe, repeated, as the median and the spread.

    This is what one turn of a closed loop costs on this machine with this adapter, the millisecond of data
    included; nothing is subtracted, because what a caller waits for is the whole call. A simulator with
    virtual time answers in well under a millisecond, which is itself worth seeing next to the hardware.
    """
    ch = 0 if channel is None else channel
    took: list[float] = []
    notes: list[str] = []
    try:                        # one call first, untimed: the first of anything pays for imports and buffers
        device.stim([ch], pulse)
        device.observe(observe_s)
    except Exception as e:
        notes.append(f"the device refused a probe pulse ({type(e).__name__}: {e}), so no round trip was measured")
        return None, None, notes
    for _ in range(repeats):
        t0 = time.perf_counter()
        try:
            device.stim([ch], pulse)
            device.observe(observe_s)
        except Exception as e:      # an adapter that cannot stimulate is not a broken adapter
            notes.append(f"the device refused a probe pulse ({type(e).__name__}: {e}), so no round trip was measured")
            return None, None, notes
        took.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(took), max(took) - min(took), notes


def settle(device: Device, *, channel: int | None = None, pulse: Pulse = PROBE,
           bin_s: float = 0.01, window_s: float = 0.5, baseline_s: float = 2.0,
           repeats: int = 40) -> tuple[float | None, list[str]]:
    """How long a pulse is still visible on the channel afterwards: the settling window, measured.

    The baseline comes first -- the same channel, no stimulus, in bins of `bin_s` -- and then `repeats`
    pulses are delivered and the bins after each are averaged, so the answer is about the device and not
    about which bin a spike happened to land in. What is reported is the end of the last bin whose averaged
    rate is still above the noise floor of that average: Poisson for the baseline rate, and the rule of
    three where a quiet channel produced no baseline spike at all, so that "nothing seen" is not read as
    "nothing possible".

    Read it as a lower bound on the window a closed loop should wait, not as a constant of the device. It
    rests on spike counts, which is all a Device offers, so a quieter channel or fewer pulses can only make
    it shorter -- which is why `compare` faults a device for settling slower than the lab declared and never
    for settling faster.
    """
    ch = 0 if channel is None else channel
    notes: list[str] = []
    nb = max(1, int(round(baseline_s / bin_s)))  # noqa: RUF046 (float division)
    base = np.array([device.observe(bin_s).counts[ch] for _ in range(nb)], dtype=float)
    base_rate = float(base.mean())
    nw = max(2, int(round(window_s / bin_s)))  # noqa: RUF046 (float division)
    curves = []
    for _ in range(repeats):
        try:
            device.stim([ch], pulse)
        except Exception as e:
            notes.append(f"the device refused a probe pulse ({type(e).__name__}: {e}), so settling was not measured")
            return None, notes
        curves.append([device.observe(bin_s).counts[ch] for _ in range(nw)])
    curve = np.asarray(curves, dtype=float).mean(axis=0) - base_rate
    floor = 3 * float(np.sqrt(max(base_rate, 3.0 / nb) / repeats))
    above = curve > floor
    if not above.any() or not above[:2].any():
        notes.append("no pulse was visible on this channel above the noise, so there was no settling to "
                     "measure; stimulate a channel the lab expects to respond, or raise --repeats")
        return None, notes
    # The response is the run of bins from the pulse onwards, not every bin that happens to clear the floor:
    # one noisy bin half a second later is not the device still settling. One bin below the floor inside the
    # run is allowed, so a single quiet bin does not cut a decay short.
    last, gap = -1, 0
    for i, hot in enumerate(above):
        if hot:
            last, gap = i, 0
        else:
            gap += 1
            if gap > 1:
                break
    if last >= nw - 1:
        notes.append(f"the channel was still above the noise at the end of the window, so settling is longer "
                     f"than {window_s * 1000:.0f} ms and was not measured; try --settle-window")
        return None, notes
    notes.append(f"peak {curve.max():.3g} spikes a bin above a baseline of {base_rate:.3g}, "
                 f"noise floor {floor:.3g}, over {repeats} pulses in bins of {bin_s * 1000:.0f} ms")
    return (last + 1) * bin_s * 1000.0, notes


def measure(device: Device, *, channel: int | None = None, repeats: int = 5,
            with_settle: bool = True, settle_repeats: int | None = None,
            settle_window_s: float | None = None) -> Measured:
    """Both timings, in one pass over the device.

    `repeats` is for the round trip, which is cheap. Settling needs its own, larger count to average a
    response out of spike counts, and `settle_repeats` pulses are what a culture actually receives, so the
    caller can lower it; the envelope still decides whether each probe pulse may be delivered at all.
    """
    m = Measured(repeats=repeats, attempted=["round_trip"] + (["settle"] if with_settle else []))
    m.round_trip_ms, m.round_trip_spread_ms, notes = round_trip(device, repeats=repeats, channel=channel)
    m.notes += notes
    if with_settle:
        kw = {}
        if settle_repeats is not None:
            kw["repeats"] = settle_repeats
        if settle_window_s is not None:
            kw["window_s"] = settle_window_s
        m.settle_ms, notes = settle(device, channel=channel, **kw)
        m.notes += notes
    return m


def compare(found: DeviceSpec, declared: DeviceSpec, measured: Measured | None = None) -> list[Difference]:
    """Every way the device in front of us differs from the lab's declaration. An empty list is agreement."""
    out: list[Difference] = []
    if declared.backend and declared.backend != found.backend:
        out.append(Difference("backend", declared.backend, found.backend,
                              f"the lab declared the {declared.backend} adapter and this is {found.backend}"))
    if declared.model and declared.model != found.model:
        out.append(Difference("model", declared.model, found.model,
                              f"the lab declared model {declared.model} and the device says {found.model}"))
    if declared.channel_count and declared.channel_count != found.channel_count:
        out.append(Difference("channel_count", declared.channel_count, found.channel_count,
                              f"the lab declared {declared.channel_count} channels and the device has "
                              f"{found.channel_count}"))
    if declared.is_simulated != found.is_simulated and (declared.channel_count or declared.electrodes):
        out.append(Difference("is_simulated", declared.is_simulated, found.is_simulated,
                              "the lab declared a simulator and this is hardware" if declared.is_simulated
                              else "the lab declared hardware and this is a simulator"))
    if declared.electrodes:
        dec = {e.channel: (e.x_um, e.y_um) for e in declared.electrodes}
        fnd = {e.channel: (e.x_um, e.y_um) for e in found.electrodes}
        if not fnd:
            out.append(Difference("electrodes", len(dec), 0,
                                  "the lab declared a layout and the adapter reports none, so the wiring "
                                  "cannot be checked"))
        else:
            missing = sorted(set(dec) - set(fnd))
            extra = sorted(set(fnd) - set(dec))
            moved = sorted(c for c in set(dec) & set(fnd)
                           if max(abs(dec[c][0] - fnd[c][0]), abs(dec[c][1] - fnd[c][1])) > 1.0)
            if missing:
                out.append(Difference("electrodes.missing", missing[:8], None,
                                      f"{len(missing)} declared channel(s) are not on the device"))
            if extra:
                out.append(Difference("electrodes.extra", None, extra[:8],
                                      f"the device has {len(extra)} channel(s) the lab did not declare"))
            if moved:
                out.append(Difference("electrodes.moved", [dec[c] for c in moved[:4]], [fnd[c] for c in moved[:4]],
                                      f"{len(moved)} channel(s) sit more than 1 um from where the lab put them"))
    for call in declared.calls:
        if call not in found.calls:
            out.append(Difference("calls", call, None, f"the lab expects {call} and the adapter does not offer it"))
    for name in ("round_trip_ms", "settle_ms"):
        dec_v = getattr(declared, name)
        if dec_v is None:
            continue
        # What was measured here decides; the adapter's own claim stands in only where nothing was measured,
        # and a measurement that was tried and failed is said so rather than quietly replaced by the claim.
        found_v, tried = measured.value(name) if measured else (None, False)
        if found_v is None and not tried:
            found_v = getattr(found, name)
        if found_v is None:
            out.append(Difference(name, dec_v, None, f"the lab declared {name} and it could not be measured here"))
        elif name == "settle_ms":
            # One-sided: a settling window longer than the lab declared is the one that spoils a loop. A
            # shorter one can be the channel or the number of pulses, so it is not held against the device.
            if float(found_v) > float(dec_v) + max(TOLERANCE_MS, TOLERANCE_FRACTION * float(dec_v)):
                out.append(Difference(name, dec_v, round(float(found_v), 3),
                                      f"the pulse was still visible {found_v:.3g} ms afterwards, longer than the "
                                      f"{dec_v} ms the lab declared"))
        elif not _agree(float(dec_v), float(found_v)):
            out.append(Difference(name, dec_v, round(float(found_v), 3),
                                  f"the lab declared {dec_v} ms and {found_v:.3g} ms was measured"))
    return out


def check(backend: str, *, options: dict | None = None, declared: DeviceSpec | None = None,
          repeats: int = 5, with_settle: bool = True, channel: int | None = None,
          settle_repeats: int | None = None, settle_window_s: float | None = None) -> dict:
    """Open the device, read its spec, measure the timings and compare them with the declaration."""
    from .backends import load_backend
    device = load_backend(backend).open(**(options or {}))
    try:
        found = spec_of(device)
        measured = measure(device, repeats=repeats, with_settle=with_settle, channel=channel,
                           settle_repeats=settle_repeats, settle_window_s=settle_window_s)
    finally:
        device.close()
    diffs = compare(found, declared, measured) if declared else []
    return {"backend": backend, "spec": found.as_dict(), "measured": measured.as_dict(),
            "declared": declared.as_dict() if declared else None,
            "differences": [d.as_dict() for d in diffs],
            "agrees": bool(declared) and not diffs}


def load_declared(path: str | Path) -> DeviceSpec:
    """A lab's declaration, as written by hand or by `cellenv backend spec --save`."""
    return DeviceSpec.from_dict(json.loads(Path(path).read_text()))
