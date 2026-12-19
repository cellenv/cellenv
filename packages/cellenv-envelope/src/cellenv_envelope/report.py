"""Explain a decision: which limit applies, which policy layer set it, and how far a plan is from it.

`Guard` answers "may this pulse go out?". The functions here answer the questions a person asks
before submitting: what is the effective limit for each item, which layer (device, lab, project,
template, health) set it, and for a whole planned schedule, which items pass and which do not.
They are pure: no audit entries, no budget changes.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .guard import Guard
from .policy import Policy, Pulse, scale_for
from .store import CultureStore

# The items a stack shows, in display order. (field, unit)
ITEMS: tuple[tuple[str, str], ...] = (
    ("max_amplitude_ua", "uA"),
    ("max_width_us", "us"),
    ("max_pulses_per_channel_per_s", "Hz"),
    ("max_channels_per_stim", "ch"),
    ("blocked_channels", ""),
    ("max_charge_per_run_nc", "nC"),
    ("max_charge_per_culture_day_nc", "nC"),
)


@dataclass(frozen=True)
class Layer:
    """One policy in a stack, with a name a person recognises (\"CL1 default\", \"Lab A v3\")."""
    kind: str          # device | lab | project | template
    name: str
    policy: Policy


def effective(layers: Iterable[Layer]) -> Policy:
    layers = list(layers)
    if not layers:
        return Policy()
    p = layers[0].policy
    for layer in layers[1:]:
        p = p.intersect(layer.policy)
    return p


def stack(layers: list[Layer], health: float | None = None) -> list[dict]:
    """Per item: each layer's value, the value in force, and the layer that set it.
    With `health`, the health tier scaling is applied last and named as its own source."""
    eff = effective(layers)
    scale = scale_for(eff.health_tiers, health) if health is not None else 1.0
    rows = []
    for field, unit in ITEMS:
        values = [getattr(layer.policy, field) for layer in layers]
        if field == "blocked_channels":
            merged = sorted(set().union(*[set(v) for v in values])) if values else []
            sources = [layers[i].kind for i, v in enumerate(values) if v]
            rows.append({"item": field, "unit": unit, "layers": [sorted(v) for v in values],
                         "effective": merged, "source": sources})
            continue
        present = [(i, v) for i, v in enumerate(values) if v is not None]
        if not present:
            rows.append({"item": field, "unit": unit, "layers": values, "effective": None, "source": []})
            continue
        v_min = min(v for _, v in present)
        source = [layers[i].kind for i, v in present if v == v_min]   # ties name every layer at the limit
        value = v_min
        if field in ("max_amplitude_ua", "max_charge_per_run_nc", "max_charge_per_culture_day_nc") and scale < 1.0:
            value = v_min * scale
            source = ["health"]
        rows.append({"item": field, "unit": unit, "layers": values, "effective": value, "source": source})
    return rows


def _check(code: str, ok: bool, value, limit, unit: str, source: list[str], message: str, **extra) -> dict:
    return {"code": code, "ok": ok, "value": value, "limit": limit, "unit": unit, "source": source,
            "message": message, **extra}


def evaluate(layers: list[Layer], schedule: list[tuple[float, list[int], Pulse]] | None,
             culture_id: str = "unassigned", health: float = 1.0, store: CultureStore | None = None,
             clock: Callable[[], float] = time.time) -> dict:
    """Check a planned schedule against a stack, item by item, without side effects.

    Every item is reported, passing or not, so a UI can show the whole panel at once. The overall
    `allowed` also runs the sequential Guard preflight, so it never disagrees with what the Guard
    would do at run time."""
    store = store if store is not None else CultureStore()
    eff = effective(layers)
    rows = {r["item"]: r for r in stack(layers, health)}
    p = eff.scaled(health)
    checks: list[dict] = []
    schedule = list(schedule or [])

    scale = scale_for(eff.health_tiers, health)
    checks.append(_check("HEALTH", scale > 0, round(health, 3), None, "", ["health"] if scale <= 0 else [],
                         f"health {health:.2f}: limits at {scale:.0%}" if scale > 0
                         else f"health {health:.2f} is below every tier of the policy", scale=scale))

    all_ch = sorted({c for _, ch, _ in schedule for c in ch})
    per_stim = max((len(ch) for _, ch, _ in schedule), default=0)
    out_of_range = [c for c in all_ch if not 0 <= c < p.channel_count]
    blocked = sorted(set(all_ch) & set(p.blocked_channels))
    ok = bool(schedule) and per_stim <= p.max_channels_per_stim and not out_of_range and not blocked
    if blocked:
        msg = f"blocked channels selected: {blocked}"
    elif out_of_range:
        msg = f"channels out of range: {out_of_range}"
    elif per_stim > p.max_channels_per_stim:
        msg = f"{per_stim} channels per stim > {p.max_channels_per_stim}"
    else:
        msg = f"{len(all_ch)} channels, none blocked" if schedule else "no stimulation planned"
    src = rows["blocked_channels"]["source"] if blocked else rows["max_channels_per_stim"]["source"]
    checks.append(_check("CHANNELS", ok or not schedule, per_stim, p.max_channels_per_stim, "ch", src, msg,
                         blocked=blocked, selected=all_ch, blocked_by_policy=sorted(p.blocked_channels)))

    if schedule:
        amp = max(pl.amplitude_ua for _, _, pl in schedule)
        lim = p.max_amplitude_ua
        checks.append(_check("AMPLITUDE", amp <= lim + 1e-12, amp, round(lim, 4), "uA",
                             rows["max_amplitude_ua"]["source"],
                             f"{amp:g} uA <= {lim:g} uA" if amp <= lim + 1e-12 else f"{amp:g} uA > limit {lim:g} uA"))
        width = max(pl.width_us for _, _, pl in schedule)
        off_step = [pl.width_us for _, _, pl in schedule if pl.width_us % p.width_step_us]
        w_ok = width <= p.max_width_us and not off_step
        checks.append(_check("WIDTH", w_ok, width, p.max_width_us, "us", rows["max_width_us"]["source"],
                             f"{width} us <= {p.max_width_us} us, step {p.width_step_us} us" if w_ok
                             else (f"{off_step[0]} us is not a multiple of {p.width_step_us} us" if off_step
                                   else f"{width} us > limit {p.max_width_us} us"), step=p.width_step_us))
        last: dict[int, float] = {}
        min_gap = None
        for t, ch, _ in sorted(schedule, key=lambda s: s[0]):
            for c in ch:
                if c in last:
                    g = t - last[c]
                    min_gap = g if min_gap is None else min(min_gap, g)
                last[c] = t
        rate = (1.0 / min_gap) if min_gap and min_gap > 0 else (float("inf") if min_gap == 0 else 0.0)
        lim_r = p.max_pulses_per_channel_per_s
        checks.append(_check("RATE", rate <= lim_r + 1e-9, round(rate, 4), lim_r, "Hz",
                             rows["max_pulses_per_channel_per_s"]["source"],
                             f"{rate:.3g} Hz <= {lim_r:g} Hz" if rate <= lim_r + 1e-9 else f"{rate:.3g} Hz > limit {lim_r:g} Hz"))
        total = sum(pl.charge_nc * len(ch) for _, ch, pl in schedule)
        lim_c = p.max_charge_per_run_nc
        checks.append(_check("RUN_BUDGET", total <= lim_c + 1e-9, round(total, 3), round(lim_c, 3), "nC",
                             rows["max_charge_per_run_nc"]["source"],
                             f"run charge {total:.1f} nC <= {lim_c:.1f} nC" if total <= lim_c + 1e-9
                             else f"run charge {total:.1f} nC > {lim_c:.1f} nC"))
    else:
        total = 0.0

    cap = p.max_charge_per_culture_day_nc
    used = store.charge_on(culture_id, clock())
    budget = {"culture": culture_id, "used_nc": round(used, 3), "added_nc": round(total, 3),
              "cap_nc": None if cap is None else round(cap, 3)}
    if cap is not None:
        checks.append(_check("CULTURE_BUDGET", used + total <= cap + 1e-9, round(used + total, 3), round(cap, 3), "nC",
                             rows["max_charge_per_culture_day_nc"]["source"],
                             f"today {used:.0f} + {total:.0f} = {used + total:.0f} nC <= {cap:.0f} nC" if used + total <= cap + 1e-9
                             else f"today {used:.0f} + {total:.0f} = {used + total:.0f} nC > {cap:.0f} nC"))

    allowed = all(c["ok"] for c in checks)
    if allowed and schedule:
        # The authoritative answer: the same sequential check the device agent will run.
        d = Guard(eff, culture_id, health, store=store.snapshot(), clock=clock).preflight(schedule)
        if not d.allowed:
            allowed = False
            for c in checks:
                if c["code"] == d.code:
                    c["ok"], c["message"] = False, d.reason
                    break
            else:
                checks.append(_check(d.code, False, None, None, "", [], d.reason))
    return {
        "allowed": allowed,
        "denied": [c["code"] for c in checks if not c["ok"]],
        "checks": checks,
        "policy": {"id": eff.id, "version": eff.version, "digest": eff.digest},
        "estimate": {"pulses": len(schedule), "charge_nc": round(total, 3)},
        "budget": budget,
    }
