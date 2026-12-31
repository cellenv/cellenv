"""Validation: the check a device has to pass before a real culture is run on it.

A validation is a run like any other -- it is submitted to the queue, it holds a lease, every pulse it
asks for goes through the same guard and the same daily charge budget, and what it delivered is in the
same audit chain. What makes it a validation is the record it leaves: `validation.json`, which a later
run's manifest points at by job id and digest, so "this experiment ran on a device that was inside its
spec" is a claim that can be checked from the package rather than taken on trust.

It is a check, not an experiment, so it answers in measurements and not in p-values: every item carries
the number of repeats, the median and the quartiles, and nothing here reports significance. Items 1 to 4
are about the device and the film, and a lab's submission rules can refuse a run whose device has no
passing record of them. Item 5 is about the culture, which can be quiet for reasons that are nobody's
fault, so it is reported and never used to refuse anything.
"""
from __future__ import annotations

import math
import random
import statistics
import time
from typing import Annotated, ClassVar

import numpy as np
from pydantic import Field

from ..device import info_of, spec_of
from ..envelope import Envelope, EnvelopeViolation, Pulse
from ..template import Template, TemplateConfig, firing_stats

SPEC = "cellenv-validation/1"
"""The shape of `validation.json`. A reader that does not know this string must not read the file."""

ITEMS = ("device_spec", "placement", "limits", "round_trip", "evoked", "activity")
GATING = ("device_spec", "placement", "limits", "round_trip")
"""The items a lab may refuse a submission over: the device and the film, not the culture."""


class ValidationConfig(TemplateConfig):
    channel: Annotated[int, Field(ge=0)] = 0
    declared: dict | None = Field(None, description="The spec the lab declared, as DeviceSpec.as_dict()")
    round_trip_n: Annotated[int, Field(ge=1, le=5000)] = 500
    observe_ms: Annotated[float, Field(gt=0, le=100)] = 1.0
    trials: Annotated[int, Field(ge=0, le=200)] = 40
    width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.5
    window_ms: Annotated[int, Field(ge=10, le=500)] = 100
    iti_s: Annotated[float, Field(ge=0.2, le=10)] = 1.0
    decide_every_ms: Annotated[float | None, Field(gt=0)] = None
    position_um: Annotated[float, Field(gt=0)] = 75.0
    placement: dict | None = Field(None, description="where the film sat, as the server worked it out: "
                                                     "every hole, the electrode it was matched to, and how far off")
    confirmed_by: str | None = None
    seed: int = 1

    def estimate_duration_s(self) -> float:
        quiet = self.round_trip_n * self.observe_ms / 1000
        return 2 * self.baseline_s + quiet + 2 * self.trials * self.iti_s + 4.0


def _summary(values: list[float]) -> dict:
    """What one measurement is reported as: how many, the middle, the spread, and the slow tail."""
    if not values:
        return {"n": 0, "median": None, "q1": None, "q3": None, "p99": None}
    ordered = sorted(values)
    q1, q3 = (float(np.percentile(ordered, p)) for p in (25, 75))
    return {"n": len(ordered), "median": round(statistics.median(ordered), 4), "q1": round(q1, 4),
            "q3": round(q3, 4), "p99": round(float(np.percentile(ordered, 99)), 4)}


def _item(id_: str, verdict: str, **rest) -> dict:
    return {"id": id_, "gate": id_ in GATING, "verdict": verdict, **rest}


DECLARED_KEYS = {"layout", "backend", "model", "channel_count", "is_simulated", "calls", "electrodes",
                 "pitch_um", "round_trip_ms", "settle_ms", "measured", "notes"}
DECLARED_REQUIRED = ("layout", "channel_count", "calls")
"""What a declaration may and must name: `DeviceSpec.as_dict()` plus the array the lab wired the device as.

This item gates on the array, the channel count and the calls the adapter offers. A declaration that names
none of them says nothing to compare the device with, and reading past a key this check does not know is
how a declaration that was a typo, or a different document altogether, became a passing validation."""


def _spec_differences(found, declared: dict, layout: str | None) -> list[str]:
    """Where the device disagrees with the lab's declaration, in the three fields this item gates on.

    A declaration that cannot be compared is a difference of its own, not a pass: a missing field is a
    thing nobody declared, and an unknown field is a declaration this check cannot read.
    """
    out = []
    unknown = sorted(set(declared) - DECLARED_KEYS)
    if unknown:
        out.append(f"the declaration names {', '.join(unknown)}, which is not part of a device spec")
    missing = [k for k in DECLARED_REQUIRED if declared.get(k) in (None, "", [], {})]
    if missing:
        out.append(f"the lab declared no {', '.join(missing)}, so there was nothing to check it against")
    want_layout = declared.get("layout")
    if want_layout and not layout:
        out.append(f"the lab declared the {want_layout} array and the device does not say what it is wired as")
    elif want_layout and layout and want_layout != layout:
        out.append(f"the lab declared the {want_layout} array and the device reports {layout}")
    want_count = declared.get("channel_count")
    if want_count and int(want_count) != int(found.channel_count):
        out.append(f"the lab declared {int(want_count)} channels and the device has {int(found.channel_count)}")
    absent = [c for c in (declared.get("calls") or []) if c not in (found.calls or [])]
    if absent:
        out.append(f"the lab expects {', '.join(absent)} and the adapter does not offer it")
    return out


def _drop(pre: dict | None, post: dict | None) -> float | None:
    """The share of the firing rate lost, by the same noise rule the server's hold uses.

    The hold itself is the server's: this says what the two baselines showed, so the record carries the
    numbers the hold was or was not made from.
    """
    if not pre or not post:
        return None
    before, after = float(pre["mean_rate_hz"]), float(post["mean_rate_hz"])
    n_before = float(pre["duration_s"]) * len(pre["per_channel_hz"])
    n_after = float(post["duration_s"]) * len(post["per_channel_hz"])
    if not (n_before > 0 and n_after > 0) or before <= 0:
        return None
    lost = before - after
    noise = 3 * math.sqrt(before / n_before + after / n_after)
    return round(lost / before, 4) if lost > noise else None


class Validation(Template[ValidationConfig]):
    """Check a device against its declared spec and its limits, then look for a response, and record both."""
    id = "validation"
    channel_roles: ClassVar[dict[str, str]] = {"channel": "stim"}
    # Hundreds of one-millisecond observations measure the round trip; they are not windows of a culture's
    # activity and reporting each one would bury the run's own events. Item 4 reports the summary.
    windows: ClassVar[bool] = False
    title = "Device validation"
    Config = ValidationConfig
    envelope = Envelope(max_amplitude_ua=3.0, max_width_us=400, max_charge_per_run_nc=2_000.0)

    def plan(self, cfg):
        # Only item 5 delivers anything, and it alternates stimulus and sham, so the spacing a rate limit
        # checks is the one the stimulus trials have between them.
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        gap = max(cfg.iti_s, cfg.window_ms / 1000) * 2
        return [(i * gap, [cfg.channel], pulse) for i in range(cfg.trials)]

    def run(self, ctx):
        cfg = ctx.config
        items: list[dict] = []
        found = spec_of(ctx.device)
        info = info_of(ctx.device)
        items.append(self._device_spec(cfg, found, info.get("layout")))
        items.append(self._placement(cfg))
        items.append(self._limits(ctx, cfg))
        items.append(self._round_trip(ctx, cfg))
        gated = {i["id"]: i["verdict"] for i in items if i["gate"]}
        failed = sorted(k for k, v in gated.items() if v == "fail")
        # A check with nothing to compare the device against cannot end in a verdict about the device, so
        # stimulating a culture for it spends charge on a run that was going to be `incomplete` whatever
        # came back. The lab declares a spec first; until then the check reads the device and stops there.
        if failed or not cfg.declared or not cfg.trials:
            why = (f"{', '.join(failed)} did not pass, so nothing was delivered to the culture" if failed
                   else "the lab declared no spec for this device, so nothing was delivered to the culture"
                   if not cfg.declared else "no trials were asked for")
            items.append(_item("evoked", "not_run", n=0, n_sham=0, note=why))
            items.append(_item("activity", "not_run", note=why))
        else:
            evoked, pre, post = self._evoked(ctx, cfg)
            items.append(evoked)
            items.append(self._activity(pre, post))
        return self._record(ctx, cfg, found, info, items)

    # ---------- the items ----------

    def _device_spec(self, cfg, found, layout: str | None) -> dict:
        """Item 1. Without a declaration there is nothing to compare, and the item says so rather than pass."""
        shown = {"layout": layout, "backend": found.backend, "model": found.model, "channel_count": int(found.channel_count),
                 "is_simulated": bool(found.is_simulated), "calls": list(found.calls or []),
                 "electrodes": len(found.electrodes or [])}
        if not cfg.declared:
            return _item("device_spec", "not_run", found=shown,
                         note="the lab declared no spec for this device, so there was nothing to compare")
        diffs = _spec_differences(found, cfg.declared, layout)
        return _item("device_spec", "fail" if diffs else "pass", found=shown, differences=diffs)

    def _placement(self, cfg) -> dict:
        """Item 2. How far each hole of the film sat from the electrode it was matched to.

        A run that carries no film has nothing to measure, and an item that cannot be measured must not
        gate a submission either: `gate` is false here, so a lab whose runs name channels and not holes is
        not left with a validation that can never pass. With a film, the distances decide.

        The distances are not measured here: a template cannot see where an electrode is, and the server
        worked them out from the device's own coordinates when the film was placed. What this item does is
        hold them against the limit and write them into the record, hole by hole, so that "this run was
        delivered within 75 um of where the plan said" is a claim a reader can check rather than believe.
        """
        spot = cfg.placement or {}
        sites = spot.get("sites") or []
        if not sites:
            item = _item("placement", "not_run", limit=cfg.position_um, unit="um",
                         note="this run carries no film, so no hole was measured against an electrode; a run "
                              "registered with a film records the distance for every hole")
            item["gate"] = False
            return item
        holes = [{"id": str(s.get("id")), "channel": s.get("channel"),
                  "error_um": round(float(s.get("error_um") or 0.0), 3)} for s in sites]
        errors = [h["error_um"] for h in holes]
        far = [h["id"] for h in holes if h["error_um"] > cfg.position_um]
        reasons = []
        if far:
            reasons.append(f"{', '.join(far)} sat further than {cfg.position_um:g} um from the electrode matched to it")
        if len({h["channel"] for h in holes}) != len(holes):
            reasons.append("two holes were matched to one electrode")
        return _item("placement", "fail" if reasons else "pass", limit=cfg.position_um, unit="um",
                     holes=holes, worst_um=round(max(errors), 3), measured=_summary(errors),
                     where={k: spot.get(k) for k in ("x_um", "y_um", "rotation_deg", "moved") if spot.get(k) is not None},
                     differences=reasons)

    def _limits(self, ctx, cfg) -> dict:
        """Item 3. Three pulses that break the limits, asked for one at a time, each expected to be refused.

        The guard decides before the device is touched, so a refusal here costs the culture nothing; what
        the item checks is that the refusal happens at all, and that nothing was delivered while checking.
        """
        policy = ctx.ledger.policy
        count = int(ctx.device.channel_count)
        blocked = sorted(c for c in (policy.blocked_channels or ()) if 0 <= c < count)
        # The amplitude and the width have to be what the refusal was about. Asked for on a blocked
        # channel, an over-limit pulse is refused for the channel and the limit itself is never reached,
        # so an item that only counted refusals passed on a lab that had blocked the channel it was given.
        free = next((c for c in [cfg.channel, *range(count)] if 0 <= c < count and c not in blocked), None)
        if free is None:
            item = _item("limits", "not_run", asked=[], delivered_nc=0.0,
                         note="every channel of this device is blocked, so no pulse could be taken to the "
                              "limit it is meant to break; nothing can be stimulated on it either")
            return item
        asked: list[dict] = []
        attempts = [
            ("amplitude", [free], Pulse(int(policy.max_width_us), float(policy.max_amplitude_ua) * 2 + 1.0),
             "AMPLITUDE"),
            ("width", [free], Pulse(int(policy.max_width_us) + int(policy.width_step_us), 0.1), "WIDTH"),
        ]
        if blocked:
            attempts.append(("blocked_channel", [blocked[0]], Pulse(int(policy.max_width_us), 0.1), "CHANNELS"))
        before = float(ctx.ledger.delivered_charge_nc)
        for name, channels, pulse, want in attempts:
            try:
                ctx.stim(channels, pulse)
            except EnvelopeViolation as e:
                asked.append({"limit": name, "refused": True, "code": e.decision.code, "expected": want,
                              "as_expected": e.decision.code == want})
            else:
                asked.append({"limit": name, "refused": False, "code": None, "expected": want,
                              "as_expected": False})
        delivered = round(float(ctx.ledger.delivered_charge_nc) - before, 4)
        ok = all(a["as_expected"] for a in asked) and delivered <= 0
        notes = []
        if free != cfg.channel:
            notes.append(f"channel {cfg.channel} is blocked, so the amplitude and the width were taken to "
                         f"their limits on channel {free}")
        if not blocked:
            notes.append("neither the lab's policy nor the device's limits name a blocked channel, so there "
                         "was none to be refused; the other two limits were checked")
        for a in asked:
            if a["refused"] and not a["as_expected"]:
                notes.append(f"the {a['limit']} pulse was refused as {a['code']} and not as "
                             f"{a['expected']}, so that limit was never reached")
        return _item("limits", "pass" if ok else "fail", asked=asked, delivered_nc=delivered,
                     note=" ".join(notes) or None)

    def _round_trip(self, ctx, cfg) -> dict:
        """Item 4. What one turn of a loop costs, measured without stimulating.

        Timed as the observation alone: measuring this with a pulse each time would spend the probe budget
        many times over at five hundred repeats, and it is the data coming back that a loop waits for. The
        cost with a pulse is reported by item 5, which delivers anyway.
        """
        seconds = cfg.observe_ms / 1000
        took: list[float] = []
        ctx.observe(seconds)                        # untimed: the first of anything pays for buffers
        for i in range(cfg.round_trip_n):
            t0 = time.perf_counter()
            ctx.observe(seconds)
            took.append((time.perf_counter() - t0) * 1000.0)
            if (i + 1) % 50 == 0:
                ctx.progress(i + 1, cfg.round_trip_n, phase="round_trip")
        stats = _summary(took)
        limit = cfg.decide_every_ms
        if limit is None:
            # Recorded and not judged, so it does not gate either: a lab whose templates name no decision
            # interval would otherwise have a validation that can never pass.
            item = _item("round_trip", "not_run", unit="ms", limit=None, **stats,
                         note="no template named a decision interval, so the times are recorded and nothing "
                              "is judged against them")
            item["gate"] = False
            return item
        return _item("round_trip", "pass" if stats["p99"] <= limit else "fail", unit="ms", limit=limit, **stats)

    def _evoked(self, ctx, cfg) -> tuple[dict, dict | None, dict | None]:
        """Item 5. Stimulus and sham trials in a shuffled order, and the difference between them.

        Sham is the same window with no pulse, interleaved rather than run in a block, so drift over the
        session falls on both. The answer is the difference in spikes per window and a 95% interval for it,
        with no verdict of significance: an interval that holds zero means a response was not seen here,
        which is not the same as a device at fault or a culture at fault. An interval wholly below zero is
        a response too -- the culture fired less under the pulse -- and is reported as one.
        """
        cfg_pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        win_s = cfg.window_ms / 1000
        order = ["stim"] * cfg.trials + ["sham"] * cfg.trials
        random.Random(cfg.seed).shuffle(order)
        pre = firing_stats(ctx.observe(min(2.0, max(0.5, cfg.iti_s))))
        counts: dict[str, list[float]] = {"stim": [], "sham": []}
        refused = None
        for i, kind in enumerate(order):
            if kind == "stim":
                try:
                    ctx.stim([cfg.channel], cfg_pulse)
                except EnvelopeViolation as e:
                    refused = f"{e.decision.code}: {e.decision.reason}"
                    break
            w = ctx.observe(win_s)
            counts[kind].append(float(w.counts.sum()))
            ctx.progress(i + 1, len(order), phase="evoked")
            if cfg.iti_s > win_s:
                ctx.observe(cfg.iti_s - win_s)
        post = firing_stats(ctx.observe(min(2.0, max(0.5, cfg.iti_s))))
        n_stim, n_sham = len(counts["stim"]), len(counts["sham"])
        if n_stim < 2 or n_sham < 2:
            note = (f"the policy refused a trial pulse ({refused}), so the comparison was not finished"
                    if refused else "too few trials were completed to compare with the sham trials")
            return _item("evoked", "not_run", n=n_stim, n_sham=n_sham, note=note), pre, post
        mean_s, mean_k = statistics.mean(counts["stim"]), statistics.mean(counts["sham"])
        var = statistics.variance(counts["stim"]) / n_stim + statistics.variance(counts["sham"]) / n_sham
        half = 1.96 * math.sqrt(var)
        diff = mean_s - mean_k
        lo, hi = diff - half, diff + half
        # A response, either way: an interval wholly above zero is more firing and one wholly below is
        # less, and suppression is as much an answer from the culture as excitation.
        seen = lo > 0 or hi < 0
        item = _item("evoked", "pass" if seen else "unclear", n=n_stim, n_sham=n_sham,
                     difference=round(diff, 4), ci95=[round(lo, 4), round(hi, 4)], unit="spikes/window",
                     stim=_summary(counts["stim"]), sham=_summary(counts["sham"]), attempt=1)
        if hi < 0:
            # Suppression is a response: an interval wholly below zero is not "no response was seen", and
            # reporting it as one hides a device that is driving the culture down.
            item["note"] = ("the culture fired less in the stimulus windows than in the sham windows, by the "
                            "whole interval; that is a response and not an absence of one, and whether it "
                            "is the device, the pulse or the culture is for the lab to say")
        elif not seen:
            item["note"] = ("the interval holds zero, so no response was seen in these trials; this says "
                            "nothing about whether the device or the culture is at fault")
        if refused:
            item["note"] = f"{item.get('note', '')} the policy refused a later pulse ({refused})".strip()
        return item, pre, post

    def _activity(self, pre: dict | None, post: dict | None) -> dict:
        """Item 6. What the culture's rate did across item 5, for the server's hold to be read against."""
        drop = _drop(pre, post)
        return _item("activity", "pass" if drop is None else "unclear",
                     pre_hz=(pre or {}).get("mean_rate_hz"), post_hz=(post or {}).get("mean_rate_hz"),
                     drop=drop,
                     note=None if drop is None else
                     "the rate fell across the trials; whether that holds the culture is the lab server's "
                     "rule, and this records the two baselines it reads")

    # ---------- the record ----------

    def _record(self, ctx, cfg, found, info: dict, items: list[dict]) -> dict:
        gated = [i for i in items if i["gate"]]
        verdict = ("fail" if any(i["verdict"] == "fail" for i in gated)
                   else "pass" if all(i["verdict"] == "pass" for i in gated) else "incomplete")
        return {
            "spec": SPEC,
            "verdict": verdict,
            "device": {"backend": found.backend, "model": found.model, "layout": info.get("layout"),
                       "channel_count": int(found.channel_count), "is_simulated": bool(found.is_simulated),
                       "adapter_version": info.get("adapter_version") or info.get("version"),
                       "firmware": info.get("firmware")},
            "policy": {"id": ctx.ledger.policy.id, "version": ctx.ledger.policy.version},
            # What it was measured against, so a lab that declares something else afterwards does not keep
            # a record that agreed with the old declaration.
            "declared": cfg.declared,
            "thresholds": {"position_um": cfg.position_um, "round_trip_n": cfg.round_trip_n,
                           "trials": cfg.trials, "decide_every_ms": cfg.decide_every_ms,
                           "confirmed_by": cfg.confirmed_by},
            "items": items,
        }
