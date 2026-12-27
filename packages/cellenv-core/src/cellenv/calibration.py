"""What a device says about itself, measured and compared with what the lab declared.

`cellenv backend check` opens a device, reads its spec, measures the two timings that matter for a
closed loop -- how long a stimulus and a short observation take to come back, and how long after a
pulse the data is usable again -- and compares all of it with the lab's own declaration. A lab that
has written down 64 electrodes at 200 um and a 100 ms settling window finds out whether the device
in front of it is wired up that way, before a culture is stimulated on the strength of the belief.

Nothing here is a safety check: the envelope decides what may be delivered. This says what is there.
Every probe pulse goes through a `Guard` first, with the lab's policy, the culture it is on and that
culture's budget, exactly as a template's pulses do, and lands in the same audit chain. A pulse the policy
denies never reaches the device, and the measurement says it was denied instead of quietly going ahead; the
waiting a rate limit implies is done on the device's own clock, so a probe never has to outrun the policy
to be measured.
"""
from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .device import Device, DeviceSpec, spec_of
from .envelope import AuditLog, Envelope, EnvelopeViolation, Guard, Pulse

PROBE = Pulse(width_us=200, amplitude_ua=1.0)
PROBE_POLICY = Envelope(id="cellenv-probe", version="1", max_amplitude_ua=1.0, max_width_us=200,
                        max_channels_per_stim=1, max_charge_per_run_nc=100.0)
"""What a check may deliver when the lab named no policy: one channel at a time, 1 uA, 200 us, 100 nC in all
-- 250 probe pulses. A lab's own policy is intersected with this, so naming a policy can only narrow it."""
TOLERANCE_MS = 0.5          # a measured time this far from the declared one, or closer, agrees with it
TOLERANCE_FRACTION = 0.25   # ... and beyond that, a quarter of the declared value still agrees
WAIT_TRIES = 8              # observations allowed while waiting out a rate limit on a rounding clock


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


class Probe:
    """A device and the guard that decides each of its probe pulses, with the waiting the policy implies.

    The guard is the one a run uses: a denied pulse raises before the device is touched, every admitted pulse
    is recorded with its charge, and the culture's daily budget is spent as it would be by a template. The
    only thing added here is `wait`, which advances the device's own clock by observing until the policy's
    minimum gap for the channel has passed. That is what makes a rate limit something a measurement waits for
    rather than something it trips over: on a simulator the clock is virtual and the wait is free, and on
    hardware it is the same observation the loop would be doing anyway.
    """

    def __init__(self, device: Device, guard: Guard):
        self.device, self.guard = device, guard
        self.delivered = 0
        self.denied: list[str] = []

    def wait(self, channel: int) -> None:
        """Observe until this channel may be stimulated again, so the policy is respected, not outrun.

        Asked again after each observation, because a device's clock is its own: a simulator that rounds a
        wait up to its bin, or hardware that returns a little early, would otherwise leave the channel a
        rounding error short of free and the next pulse would be denied with `RATE`.
        """
        for _ in range(WAIT_TRIES):
            left = self.guard.wait_s(self.device.now(), [channel])
            if left <= 0:
                return
            self.device.observe(left)

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        """One probe pulse: admitted first, delivered second, recorded either way. Raises on a denial."""
        entry = self.guard.admit(self.device.now(), channels, pulse)
        try:
            t = self.device.stim(channels, pulse)
        except BaseException as e:
            self.guard.stim_failed(entry, e)
            raise
        self.guard.stim_delivered(entry, t)
        self.delivered += 1
        return t


def planned_charge_nc(pulse: Pulse, repeats: int, with_settle: bool, settle_repeats: int) -> float:
    """What a check is about to spend on one channel, so it can be said before anything is delivered."""
    pulses = repeats + 1 + (settle_repeats if with_settle else 0)   # +1: the untimed warm-up call
    return pulse.charge_nc * pulses


def probe_for(device: Device, *, policy: Envelope | None = None, culture_id: str = "unassigned",
              health: float = 1.0, audit: AuditLog | None = None, store=None) -> Probe:
    """A probe whose guard holds the lab's policy narrowed by what a check may deliver at all."""
    narrowed = PROBE_POLICY if policy is None else policy.intersect(PROBE_POLICY)
    if device.channel_count < narrowed.channel_count:
        from dataclasses import replace
        narrowed = replace(narrowed, id=f"{narrowed.id}&device-{device.channel_count}ch",
                           channel_count=device.channel_count,
                           blocked_channels=frozenset(c for c in narrowed.blocked_channels
                                                      if c < device.channel_count))
    guard = Guard(narrowed, culture_id, health, audit=audit if audit is not None else AuditLog(),
                  **({"store": store} if store is not None else {}))
    return Probe(device, guard)


def round_trip(probe: Probe, *, repeats: int = 5, channel: int | None = None,
               observe_s: float = 0.001, pulse: Pulse = PROBE) -> tuple[float | None, float | None, list[str]]:
    """Wall-clock time of one admitted stim plus a 1 ms observe, repeated, as the median and the spread.

    This is what one turn of a closed loop costs on this machine with this adapter, the millisecond of data
    included; nothing is subtracted, because what a caller waits for is the whole call. The wait a rate limit
    implies happens before the clock starts, so the policy is respected without being timed. A simulator with
    virtual time answers in well under a millisecond, which is itself worth seeing next to the hardware.
    """
    ch = 0 if channel is None else channel
    device = probe.device
    took: list[float] = []
    notes: list[str] = []
    for i in range(repeats + 1):        # the first is untimed: the first of anything pays for buffers
        probe.wait(ch)
        t0 = time.perf_counter()
        try:
            probe.stim([ch], pulse)
            device.observe(observe_s)
        except EnvelopeViolation as e:
            notes.append(f"the policy denied a probe pulse ({e.decision.code}: {e.decision.reason}), "
                         "so no round trip was measured")
            probe.denied.append(e.decision.code)
            return None, None, notes
        except Exception as e:          # an adapter that cannot stimulate is not a broken adapter
            notes.append(f"the device refused a probe pulse ({type(e).__name__}: {e}), so no round trip was measured")
            return None, None, notes
        if i:
            took.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(took), max(took) - min(took), notes


def settle(probe: Probe, *, channel: int | None = None, pulse: Pulse = PROBE,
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
    check_settle_args(bin_s=bin_s, window_s=window_s, baseline_s=baseline_s, repeats=repeats)
    ch = 0 if channel is None else channel
    device = probe.device
    notes: list[str] = []
    nb = max(1, int(round(baseline_s / bin_s)))  # noqa: RUF046 (float division)
    base = np.array([device.observe(bin_s).counts[ch] for _ in range(nb)], dtype=float)
    base_rate = float(base.mean())
    nw = max(2, int(round(window_s / bin_s)))  # noqa: RUF046 (float division)
    curves = []
    for _ in range(repeats):
        probe.wait(ch)
        try:
            probe.stim([ch], pulse)
        except EnvelopeViolation as e:
            notes.append(f"the policy denied a probe pulse ({e.decision.code}: {e.decision.reason}), "
                         "so settling was not measured")
            probe.denied.append(e.decision.code)
            return None, notes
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


def check_settle_args(*, bin_s: float = 0.01, window_s: float = 0.5, baseline_s: float = 2.0,
                      repeats: int = 40) -> None:
    """Refuse a settling measurement that cannot work, before a single pulse is delivered for it."""
    named = {"window_s": window_s, "bin_s": bin_s, "baseline_s": baseline_s}
    for name, value in named.items():
        if not math.isfinite(value):
            raise ValueError(f"{name} is {value}, which is not a length of time")
    if bin_s <= 0 or baseline_s <= 0 or repeats < 1:
        raise ValueError(f"settling needs a positive bin and baseline and at least one pulse, and got "
                         f"bin_s={bin_s}, baseline_s={baseline_s}, repeats={repeats}")
    if window_s < 2 * bin_s:
        raise ValueError(f"settling needs a window of at least two bins, and got window_s={window_s} "
                         f"against bin_s={bin_s}")


def measure(probe: Probe, *, channel: int | None = None, repeats: int = 5,
            with_settle: bool = True, settle_repeats: int | None = None,
            settle_window_s: float | None = None) -> Measured:
    """Both timings, in one pass over the device.

    `repeats` is for the round trip, which is cheap. Settling needs its own, larger count to average a
    response out of spike counts, and `settle_repeats` pulses are what a culture actually receives, so the
    caller can lower it; the envelope still decides whether each probe pulse may be delivered at all.
    """
    m = Measured(repeats=repeats, attempted=["round_trip"] + (["settle"] if with_settle else []))
    m.round_trip_ms, m.round_trip_spread_ms, notes = round_trip(probe, repeats=repeats, channel=channel)
    m.notes += notes
    if with_settle:
        kw = {}
        if settle_repeats is not None:
            kw["repeats"] = settle_repeats
        if settle_window_s is not None:
            kw["window_s"] = settle_window_s
        m.settle_ms, notes = settle(probe, channel=channel, **kw)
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
          settle_repeats: int | None = None, settle_window_s: float | None = None,
          policy: Envelope | None = None, culture_id: str = "unassigned", health: float = 1.0,
          audit: AuditLog | None = None, confirmed: bool = False, store=None) -> dict:
    """Open the device, read its spec, measure the timings under a guard, and compare with the declaration.

    The guard is the lab's policy narrowed by `PROBE_POLICY`, on the culture named, with the same audit
    chain a run would write. The report carries that chain, so what a check delivered is as answerable as
    what a run delivered.
    """
    from .backends import load_backend
    audit = audit if audit is not None else AuditLog()
    device = load_backend(backend).open(**(options or {}))
    try:
        found = spec_of(device)
        count = found.channel_count or device.channel_count
        ch = 0 if channel is None else channel
        if not 0 <= ch < max(1, count):
            raise ValueError(f"channel {ch} is not on this device, which has {count} channels "
                             f"(0 to {count - 1})")
        # Both the spec and the device itself have to say "simulator"; either one saying otherwise, or
        # saying nothing at all, counts as hardware. An adapter whose spec() claims a simulator while the
        # device says otherwise is exactly the case where a wrong guess delivers into a real culture, and
        # the cost of being wrong the other way is a refusal with --channel and --yes in it.
        simulated = found.is_simulated and bool(getattr(device, "is_simulated", False))
        # A confirmation is about pulses leaving for a culture, which is a different question from whether
        # the data is simulated: a replay of a real recording is not simulated and still delivers nothing.
        # An adapter that does not say it offers stim is not stimulated at all here (see below), so there is
        # nothing to confirm -- but the two have to stay one decision. Waiving the confirmation while still
        # calling stim() would mean an adapter that forgot to list its calls gets probed without a yes.
        delivers = "stim" in (found.calls or [])
        if not simulated and delivers:
            # A check delivers real pulses into a real culture. On hardware the channel is the operator's to
            # name -- channel 0 is a default, not a decision -- and the run waits for a yes it can point to.
            if channel is None:
                raise ValueError("this is not a simulator, so name the channel to probe with --channel; a "
                                 "check delivers pulses into whatever is on it")
            if not confirmed:
                raise ValueError("this is not a simulator, so confirm the probe with --yes after reading the "
                                 "charge it will deliver")
        if with_settle:
            kw = {k: v for k, v in (("repeats", settle_repeats), ("window_s", settle_window_s))
                  if v is not None}
            check_settle_args(**kw)
        probe = probe_for(device, policy=policy, culture_id=culture_id, health=health, audit=audit,
                          store=store)
        if not delivers:
            # Nothing is delivered to a device that does not say it can stimulate, which is the other half
            # of waiving the confirmation above: an adapter that left `stim` out of its calls, or spelled it
            # differently, is not probed on the strength of our guess about what it can take. Both timings
            # stay unmeasured and the check ends at 2, with the reason.
            measured = Measured(repeats=repeats,
                                attempted=["round_trip"] + (["settle"] if with_settle else []))
            measured.notes.append(
                f"the {found.backend or backend} adapter does not list stim among the calls it offers "
                f"({', '.join(found.calls or []) or 'none'}), so no pulse was delivered and neither timing "
                "could be measured; a device that can stimulate says so in spec().calls")
        else:
            planned = planned_charge_nc(PROBE, repeats, with_settle,
                                        40 if settle_repeats is None else settle_repeats)
            room = probe.guard.policy.max_charge_per_run_nc
            if planned > room + 1e-9:
                # Known before the first pulse, so it is said before the first pulse rather than after a
                # hundred of them: a run that cannot finish should not start.
                raise ValueError(f"this check would deliver {planned:.3g} nC and the policy allows "
                                 f"{room:.3g} nC in one run, so it would stop part way; lower --repeats or "
                                 f"--settle-repeats, or raise the policy's charge per run")
            measured = measure(probe, repeats=repeats, with_settle=with_settle, channel=channel,
                               settle_repeats=settle_repeats, settle_window_s=settle_window_s)
    finally:
        device.close()
    diffs = compare(found, declared, measured) if declared else []
    return {"backend": backend, "spec": found.as_dict(), "measured": measured.as_dict(),
            "declared": declared.as_dict() if declared else None,
            "differences": [d.as_dict() for d in diffs],
            "agrees": bool(declared) and not diffs,
            "measured_everything_tried": all(measured.value(f"{name}_ms")[0] is not None
                                             for name in measured.attempted),
            "delivered": {"channel": 0 if channel is None else channel, "pulses": probe.delivered,
                          "charge_nc": round(probe.guard.delivered_charge_nc, 4),
                          "denied": probe.denied, "culture": culture_id,
                          "policy": {"id": probe.guard.policy.id, "version": probe.guard.policy.version,
                                     "digest": probe.guard.policy.digest}},
            "audit": audit.entries if hasattr(audit, "entries") else None}


def load_declared(path: str | Path) -> DeviceSpec:
    """A lab's declaration, as written by hand or by `cellenv backend spec --save`.

    Hand-written is the point, so a mistake in it is answered with the mistake rather than with a traceback:
    a list where an object belongs, or an electrode with no coordinates, says which one and what is missing.
    """
    raw = json.loads(Path(path).read_text())
    if not isinstance(raw, dict):
        raise ValueError(f"a declaration is a JSON object with keys like backend and channel_count, "
                         f"and this file holds a {type(raw).__name__}")
    for i, e in enumerate(raw.get("electrodes") or []):
        if not isinstance(e, dict):
            raise ValueError(f"electrode {i} is a {type(e).__name__}, and an electrode is an object with "
                             "channel, x_um and y_um")
        missing = [k for k in ("channel", "x_um", "y_um") if e.get(k) is None]
        if missing:
            raise ValueError(f"electrode {i} has no {' and no '.join(missing)}; every electrode needs "
                             "channel, x_um and y_um")
    try:
        return DeviceSpec.from_dict(raw)
    except (TypeError, ValueError) as e:
        raise ValueError(f"the declaration could not be read: {e}") from None
