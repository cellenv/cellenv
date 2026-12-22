"""Policy: the limit spec. Plain data, JSON round-trip, stable digest, composition by intersection."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import warnings
from dataclasses import asdict, dataclass, field, fields, replace

from .decision import Decision, EnvelopeViolation

SPEC = "cellenv-envelope/1"
LEGACY_SPECS = frozenset({"mosa-envelope/1"})   # same format, written before the project was renamed


@dataclass(frozen=True)
class Pulse:
    """Charge-balanced biphasic pulse: cathodic phase first, then an anodic phase of equal charge."""
    width_us: int
    amplitude_ua: float

    @property
    def charge_nc(self) -> float:
        return 2 * self.amplitude_ua * self.width_us / 1000.0   # uA*us = pC per phase, two phases, in nC


def scale_for(tiers: tuple[tuple[float, float], ...], health: float) -> float:
    """tiers = ((min_health, scale), ...): the scale of the highest tier whose min_health <= health."""
    best = 0.0
    for min_h, s in sorted(tiers):
        if health >= min_h:
            best = s
    return best


@dataclass(frozen=True)
class Policy:
    id: str = "default"
    version: str = "1"
    channel_count: int = 64
    max_amplitude_ua: float = 3.0
    max_width_us: int = 400
    width_step_us: int = 20
    max_channels_per_stim: int = 8
    max_pulses_per_channel_per_s: float = 20.0
    max_charge_per_run_nc: float = 5_000.0
    max_charge_per_culture_day_nc: float | None = None      # cumulative across jobs and users
    blocked_channels: frozenset[int] = field(default_factory=frozenset)
    # Health-linked scaling of amplitude and charge budgets. Default: always full scale.
    health_tiers: tuple[tuple[float, float], ...] = ((0.0, 1.0),)

    def __post_init__(self) -> None:
        """A policy that cannot be enforced is not a policy, so a malformed one is refused at construction.

        Every check here exists because the alternative is worse than a refusal. A `width_step_us` of 0 or a
        rate of 0 reaches the guard as a ZeroDivisionError rather than a denial, and an exception out of the
        guard leaves whether the device fails closed up to whoever happens to catch it. A health scale above
        1 is quieter and worse: it multiplies `max_amplitude_ua` upward, so a policy that reads
        `max_amplitude_ua: 3.0` can admit 25 uA while the file an operator reviews still says 3.
        """
        def need(ok: bool, what: str) -> None:
            if not ok:
                raise ValueError(f"policy {self.id!r}: {what}")

        need(self.channel_count >= 1, f"channel_count must be at least 1, got {self.channel_count}")
        # 0 is allowed here and nowhere else: scaling by a health tier of 0 produces exactly that, and a
        # ceiling of 0 denies every pulse, which is the direction a safety limit is allowed to fail in.
        need(self.max_amplitude_ua >= 0, f"max_amplitude_ua cannot be negative, got {self.max_amplitude_ua}")
        need(self.max_width_us > 0, f"max_width_us must be above 0, got {self.max_width_us}")
        need(self.width_step_us >= 1, f"width_step_us must be at least 1, got {self.width_step_us}")
        need(self.max_channels_per_stim >= 1,
             f"max_channels_per_stim must be at least 1, got {self.max_channels_per_stim}")
        need(self.max_pulses_per_channel_per_s > 0,
             f"max_pulses_per_channel_per_s must be above 0, got {self.max_pulses_per_channel_per_s}")
        need(self.max_charge_per_run_nc >= 0,
             f"max_charge_per_run_nc cannot be negative, got {self.max_charge_per_run_nc}")
        need(self.max_charge_per_culture_day_nc is None or self.max_charge_per_culture_day_nc >= 0,
             f"max_charge_per_culture_day_nc cannot be negative, got {self.max_charge_per_culture_day_nc}")
        bad = sorted(c for c in self.blocked_channels if not 0 <= c < self.channel_count)
        need(not bad, f"blocked_channels outside 0..{self.channel_count - 1}: {bad}")
        need(bool(self.health_tiers), "health_tiers cannot be empty; the default is [[0.0, 1.0]]")
        seen: set[float] = set()
        for t in self.health_tiers:
            need(len(t) == 2, f"each health tier is [min_health, scale], got {list(t)}")
            min_h, scale = t
            need(0.0 <= min_h <= 1.0, f"health tier threshold {min_h} is outside 0..1")
            need(0.0 <= scale <= 1.0,
                 f"health tier scale {scale} is outside 0..1; a scale above 1 would raise "
                 f"max_amplitude_ua above the {self.max_amplitude_ua:g} uA this policy states")
            need(min_h not in seen, f"health tier threshold {min_h} appears twice")
            seen.add(min_h)

    def warnings(self) -> list[str]:
        """What is valid here but probably not meant. SPEC section 5 accepts tiers whose scale falls as health
        rises, so this is said rather than refused."""
        tiers = sorted(self.health_tiers)
        return [f"policy {self.id!r}: health {lo:g} allows scale {s_lo:g} but health {hi:g} only {s_hi:g}, "
                f"so a less healthy culture may be stimulated harder"
                for (lo, s_lo), (hi, s_hi) in itertools.pairwise(tiers) if s_hi < s_lo]

    # ---- single-stim checks (stateless) ----
    def check_channels_d(self, channels: list[int]) -> Decision:
        if not channels or len(channels) > self.max_channels_per_stim:
            return Decision.deny("CHANNELS", f"1..{self.max_channels_per_stim} channels per stim, got {len(channels)}")
        bad = [c for c in channels if not 0 <= c < self.channel_count]
        if bad:
            return Decision.deny("CHANNELS", f"channels out of range: {bad}")
        blocked = sorted(set(channels) & set(self.blocked_channels))
        if blocked:
            return Decision.deny("CHANNELS", f"channels blocked by policy {self.id}: {blocked}")
        return Decision.ok()

    def check_pulse_d(self, pulse: Pulse) -> Decision:
        if not 0 < pulse.amplitude_ua <= self.max_amplitude_ua + 1e-12:
            return Decision.deny("AMPLITUDE", f"{pulse.amplitude_ua} uA outside (0, {self.max_amplitude_ua:g}]")
        if not 0 < pulse.width_us <= self.max_width_us or pulse.width_us % self.width_step_us:
            return Decision.deny("WIDTH", f"{pulse.width_us} us must be a multiple of {self.width_step_us} up to {self.max_width_us}")
        return Decision.ok()

    def check(self, channels: list[int], pulse: Pulse) -> Decision:
        d = self.check_channels_d(channels)
        return d if not d.allowed else self.check_pulse_d(pulse)

    # raising variants (the first cellenv API)
    def check_pulse(self, pulse: Pulse) -> None:
        d = self.check_pulse_d(pulse)
        if not d.allowed:
            raise EnvelopeViolation(d)

    def check_channels(self, channels: list[int]) -> None:
        d = self.check_channels_d(channels)
        if not d.allowed:
            raise EnvelopeViolation(d)

    # ---- derived policies ----
    def scaled(self, health: float) -> Policy:
        """The policy in force for a culture at this health score (0..1)."""
        s = scale_for(self.health_tiers, health)
        cday = self.max_charge_per_culture_day_nc
        return replace(self, id=f"{self.id}@h{health:.2f}", max_amplitude_ua=self.max_amplitude_ua * s,
                       max_charge_per_run_nc=self.max_charge_per_run_nc * s,
                       max_charge_per_culture_day_nc=None if cday is None else cday * s,
                       health_tiers=((0.0, 1.0),))

    def intersect(self, other: Policy) -> Policy:
        """Strictest combination. Used to stack lab policy, template envelope and device limits."""
        def mn(a, b):
            return b if a is None else a if b is None else min(a, b)
        thresholds = sorted({t for t, _ in self.health_tiers} | {t for t, _ in other.health_tiers})
        tiers = tuple((t, min(scale_for(self.health_tiers, t), scale_for(other.health_tiers, t))) for t in thresholds)
        return Policy(
            id=f"{self.id}&{other.id}", version=f"{self.version}&{other.version}",
            channel_count=min(self.channel_count, other.channel_count),
            max_amplitude_ua=min(self.max_amplitude_ua, other.max_amplitude_ua),
            max_width_us=min(self.max_width_us, other.max_width_us),
            width_step_us=math.lcm(self.width_step_us, other.width_step_us),
            max_channels_per_stim=min(self.max_channels_per_stim, other.max_channels_per_stim),
            max_pulses_per_channel_per_s=min(self.max_pulses_per_channel_per_s, other.max_pulses_per_channel_per_s),
            max_charge_per_run_nc=min(self.max_charge_per_run_nc, other.max_charge_per_run_nc),
            max_charge_per_culture_day_nc=mn(self.max_charge_per_culture_day_nc, other.max_charge_per_culture_day_nc),
            # Union, then clipped to the channels that still exist: a channel at or above the new
            # channel_count is already denied by the range check, so dropping it blocks nothing extra,
            # and keeping it would make the stacked policy one that from_dict would refuse.
            blocked_channels=frozenset(c for c in (frozenset(self.blocked_channels)
                                                   | frozenset(other.blocked_channels))
                                       if c < min(self.channel_count, other.channel_count)),
            health_tiers=tiers,
        )

    # ---- serialisation ----
    def to_dict(self) -> dict:
        d = asdict(self)
        d["blocked_channels"] = sorted(self.blocked_channels)
        d["health_tiers"] = [list(t) for t in self.health_tiers]
        return {"spec": SPEC, **d}

    @classmethod
    def from_dict(cls, d: dict) -> Policy:
        d = dict(d)
        spec = d.pop("spec", SPEC)
        if spec != SPEC and spec not in LEGACY_SPECS:
            raise ValueError(f"unsupported policy spec {spec!r}, expected {SPEC!r}")
        known = {f.name for f in fields(cls)}
        unknown = set(d) - known
        if unknown:
            raise ValueError(f"unknown policy fields: {sorted(unknown)}")
        if "blocked_channels" in d:
            d["blocked_channels"] = frozenset(d["blocked_channels"])
        if "health_tiers" in d:
            d["health_tiers"] = tuple(tuple(t) for t in d["health_tiers"])
        return cls(**d)

    @classmethod
    def load(cls, path: str) -> Policy:
        with open(path) as f:
            p = cls.from_dict(json.load(f))
        for w in p.warnings():
            warnings.warn(w, stacklevel=2)
        return p

    @property
    def digest(self) -> str:
        """sha256 of the canonical JSON: names exactly which limits were in force."""
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
