"""Guard: the single gate every stimulation passes through, on the gateway (preflight) and on the
device agent (admit). Stateless limits come from the Policy; stateful ones (rate, run budget,
culture budget) from the Guard and the CultureStore."""
from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable
from numbers import Integral

from .audit import AuditLog
from .decision import Decision, EnvelopeViolation
from .policy import Policy, Pulse, scale_for
from .store import CultureStore


def _finite(x: float | None) -> float | None:
    """A number the audit log can hold as JSON; NaN and infinity are not."""
    return x if x is not None and math.isfinite(x) else None


class Guard:
    def __init__(self, policy: Policy, culture_id: str = "unassigned", health: float = 1.0,
                 store: CultureStore | None = None, audit: AuditLog | None = None,
                 clock: Callable[[], float] = time.time):
        if not 0.0 <= health <= 1.0:            # 50 meant as a percentage would read as perfect health
            raise ValueError(f"health must be between 0 and 1, got {health}")
        self.base_policy, self.culture_id, self.health = policy, culture_id, health
        self.policy = policy.scaled(health)
        self.store = store if store is not None else CultureStore()
        self.audit = audit if audit is not None else AuditLog()
        self.clock = clock
        self.total_charge_nc = 0.0
        self._last_stim_s: dict[int, float] = {}
        self.denied = 0
        self.failed = 0                 # admitted, but the device raised
        self.delivered = 0              # admitted, and the device returned
        self.delivered_charge_nc = 0.0
        self.audit.append({"kind": "open", "culture": culture_id, "health": health,
                           "policy": {"id": policy.id, "version": policy.version, "digest": policy.digest}})

    # ---- decision only, no side effects ----
    def wait_s(self, t_s: float, channels: list[int]) -> float:
        """How long from `t_s` until these channels may all be stimulated again under the rate limit.

        0 when they may be stimulated now. A caller that would otherwise be denied with `RATE` can wait this
        out instead of tripping over it -- which is what a measurement does, so that a policy's own pace is
        something it respects rather than something it fails. Nothing else is looked at here: the limits on
        amplitude, width, channels and charge are not things waiting fixes, so they stay with `check`.
        """
        gap = 1.0 / self.policy.max_pulses_per_channel_per_s
        if not math.isfinite(t_s):
            return 0.0
        left = [gap - (t_s - last) for c in channels
                if (last := self._last_stim_s.get(c)) is not None and math.isfinite(last)]
        return max([0.0, *left])

    def check(self, t_s: float, channels: list[int], pulse: Pulse) -> Decision:
        p = self.policy
        if scale_for(self.base_policy.health_tiers, self.health) <= 0:
            return Decision.deny("HEALTH", f"culture {self.culture_id} health {self.health:.2f} is below every tier of policy {self.base_policy.id}")
        odd = [c for c in channels if not isinstance(c, Integral)]
        if odd:                                 # 5.5 is in range, and would slip past a block on 5
            return Decision.deny("CHANNELS", f"channels must be whole numbers: {odd}")
        d = p.check(channels, pulse)
        if not d.allowed:
            return d
        if not math.isfinite(t_s):              # every comparison with NaN is false, so no gap would be too short
            return Decision.deny("RATE", f"the device clock reads {t_s}, so the time since the last pulse is unknown")
        twice = sorted({c for c in channels if channels.count(c) > 1})
        if twice:
            return Decision.deny("RATE", f"channels listed more than once in one pulse: {twice}")
        gap = 1.0 / p.max_pulses_per_channel_per_s
        for c in channels:
            last = self._last_stim_s.get(c)
            if last is not None and t_s - last < gap - 1e-9:
                return Decision.deny("RATE", f"channel {c} again after {t_s - last:.3f}s (< {gap:.3f}s)")
        added = pulse.charge_nc * len(channels)
        if self.total_charge_nc + added > p.max_charge_per_run_nc + 1e-9:
            return Decision.deny("RUN_BUDGET", f"run charge would reach {self.total_charge_nc + added:.1f} nC (> {p.max_charge_per_run_nc:.1f})")
        cap = p.max_charge_per_culture_day_nc
        if cap is not None:
            used = self.store.charge_on(self.culture_id, self.clock())
            if used + added > cap + 1e-9:
                return self._over_culture_budget(used + added, cap)
        return Decision.ok()

    def _over_culture_budget(self, would_reach: float, cap: float) -> Decision:
        return Decision.deny("CULTURE_BUDGET", f"culture {self.culture_id} would reach {would_reach:.1f} nC today (> {cap:.1f})")

    # ---- decision + record; raises on deny, so a denied pulse never reaches the device ----
    def admit(self, t_s: float, channels: list[int], pulse: Pulse) -> dict:
        channels = list(channels)
        d = self.check(t_s, channels, pulse)
        rec = {"t_s": _finite(round(t_s, 6)),
               "channels": [int(c) if isinstance(c, Integral) else str(c) for c in channels],
               "width_us": _finite(pulse.width_us), "amplitude_ua": _finite(pulse.amplitude_ua)}
        added = pulse.charge_nc * len(channels)
        if d.allowed:
            # check() read the culture's budget; another process may have spent it since, so the store decides
            # again as it records.
            now, cap = self.clock(), self.policy.max_charge_per_culture_day_nc
            if not self.store.spend(self.culture_id, now, added, cap):
                d = self._over_culture_budget(self.store.charge_on(self.culture_id, now) + added, cap)
        if not d.allowed:
            self.denied += 1
            self.audit.append({"kind": "deny", "code": d.code, "reason": d.reason, **rec})
            raise EnvelopeViolation(d)
        for c in channels:
            self._last_stim_s[c] = t_s
        self.total_charge_nc += added
        return self.audit.append({"kind": "stim", "charge_nc": round(added, 4), **rec})

    def stim_delivered(self, entry: dict, t_s: float | None = None) -> dict:
        """Record that the device returned from an admitted pulse, and when it says it delivered it.

        `stim` says a pulse was allowed; this says it happened. A `stim` with neither this nor `stim_failed`
        after it is one nobody can vouch for: the process stopped while the device had it. A pulse delivered
        later than it was admitted also moves the rate limit's clock, which counts from the culture's side."""
        t = _finite(float(t_s)) if t_s is not None else None
        if t is not None:
            for c in entry["channels"]:
                self._last_stim_s[c] = max(t, self._last_stim_s.get(c, t))
        done = self.audit.append({"kind": "stim_delivered", "stim_seq": entry["seq"],
                                  "t_s": round(t, 6) if t is not None else None})
        self.delivered += 1
        self.delivered_charge_nc += entry["charge_nc"]
        return done

    def stim_failed(self, entry: dict, error: BaseException) -> dict:
        """Record that the device raised on an admitted pulse (`entry` is what `admit` returned).

        The charge stays counted: a device that raised may still have delivered some or all of the pulse, and
        a budget that is given back on an error is one a failing device can overrun."""
        self.failed += 1
        return self.audit.append({"kind": "stim_failed", "stim_seq": entry["seq"],
                                  "error": f"{type(error).__name__}: {error}"})

    @property
    def entries(self) -> list[dict]:
        """Admitted stimulations only (the stim ledger). One the device then failed on is still here, and has
        a `stim_failed` entry in the audit log naming its `seq`."""
        return [e for e in self.audit.entries if e["kind"] == "stim"]

    # ---- gateway-side dry run of a planned schedule ----
    def preflight(self, schedule: Iterable[tuple[float, list[int], Pulse]]) -> Decision:
        trial = Guard(self.base_policy, self.culture_id, self.health, store=self.store.snapshot(),
                      audit=AuditLog(), clock=self.clock)
        for i, (t, ch, pulse) in enumerate(schedule):
            d = trial.check(t, list(ch), pulse)
            if not d.allowed:
                return Decision.deny(d.code, f"step {i} at t={t:.3f}s: {d.reason}")
            trial.admit(t, list(ch), pulse)
        return Decision.ok()
