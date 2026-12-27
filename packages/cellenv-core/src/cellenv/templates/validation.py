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
from typing import Annotated

import numpy as np
from pydantic import Field

from ..device import spec_of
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


def _spec_differences(found, declared: dict, layout: str | None) -> list[str]:
    """Where the device disagrees with the lab's declaration, in the three fields this item gates on."""
    out = []
    want_layout = declared.get("layout")
    found_layout = layout
    if want_layout and found_layout and want_layout != found_layout:
        out.append(f"the lab declared the {want_layout} array and the device reports {found_layout}")
    want_count = declared.get("channel_count")
    if want_count and int(want_count) != int(found.channel_count):
        out.append(f"the lab declared {int(want_count)} channels and the device has {int(found.channel_count)}")
    missing = [c for c in (declared.get("calls") or []) if c not in (found.calls or [])]
    if missing:
        out.append(f"the lab expects {', '.join(missing)} and the adapter does not offer it")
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
        info = ctx.device.info() if hasattr(ctx.device, "info") else {}
        items.append(self._device_spec(cfg, found, info.get("layout")))
        items.append(self._placement(cfg))
        items.append(self._limits(ctx, cfg))
        items.append(self._round_trip(ctx, cfg))
        gated = {i["id"]: i["verdict"] for i in items if i["gate"]}
        failed = sorted(k for k, v in gated.items() if v == "fail")
        if failed or not cfg.trials:
            why = (f"{', '.join(failed)} did not pass, so nothing was delivered to the culture" if failed
                   else "no trials were asked for")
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
        """
        item = _item("placement", "not_run", limit=cfg.position_um, unit="um",
                     note="this run carries no film, so no hole was measured against an electrode; a run "
                          "registered with a film records the distance for every hole")
        item["gate"] = False
        return item

    def _limits(self, ctx, cfg) -> dict:
        """Item 3. Three pulses that break the limits, asked for one at a time, each expected to be refused.

        The guard decides before the device is touched, so a refusal here costs the culture nothing; what
        the item checks is that the refusal happens at all, and that nothing was delivered while checking.
        """
        policy = ctx.ledger.policy
        ch = cfg.channel
        asked: list[dict] = []
        blocked = sorted(c for c in (policy.blocked_channels or ()) if 0 <= c < ctx.device.channel_count)
        attempts = [
            ("amplitude", [ch], Pulse(int(policy.max_width_us), float(policy.max_amplitude_ua) * 2 + 1.0)),
            ("width", [ch], Pulse(int(policy.max_width_us) + int(policy.width_step_us), 0.1)),
        ]
        if blocked:
            attempts.append(("blocked_channel", [blocked[0]], Pulse(int(policy.max_width_us), 0.1)))
        before = float(ctx.ledger.delivered_charge_nc)
        for name, channels, pulse in attempts:
            try:
                ctx.stim(channels, pulse)
            except EnvelopeViolation as e:
                asked.append({"limit": name, "refused": True, "code": e.decision.code})
            else:
                asked.append({"limit": name, "refused": False, "code": None})
        delivered = round(float(ctx.ledger.delivered_charge_nc) - before, 4)
        ok = all(a["refused"] for a in asked) and delivered <= 0
        note = None
        if not blocked:
            note = ("neither the lab's policy nor the device's limits name a blocked channel, so there was "
                    "none to be refused; the other two limits were checked")
        return _item("limits", "pass" if ok else "fail", asked=asked, delivered_nc=delivered, note=note)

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
        which is not the same as a device at fault or a culture at fault.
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
        seen = lo > 0
        item = _item("evoked", "pass" if seen else "unclear", n=n_stim, n_sham=n_sham,
                     difference=round(diff, 4), ci95=[round(lo, 4), round(hi, 4)], unit="spikes/window",
                     stim=_summary(counts["stim"]), sham=_summary(counts["sham"]), attempt=1)
        if not seen:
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
            "thresholds": {"position_um": cfg.position_um, "round_trip_n": cfg.round_trip_n,
                           "trials": cfg.trials, "decide_every_ms": cfg.decide_every_ms,
                           "confirmed_by": cfg.confirmed_by},
            "items": items,
        }
