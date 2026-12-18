"""Device default limits: the first layer of every policy stack.

These are the device's own hard limits as far as they are publicly known, not safe values for a
culture: labs narrow them with their lab policy. CL1: the CL API rejects pulses above 9.0 uA by
default (cl-sdk 1.0.1 StimDesign); pulse widths are quantised to 20 us."""
from cellenv.envelope import Policy

DEFAULTS = {
    "cl1": dict(max_amplitude_ua=9.0, max_width_us=1000, width_step_us=20, max_channels_per_stim=64,
                max_pulses_per_channel_per_s=20.0, max_charge_per_run_nc=1_000_000.0),
    "sim": dict(max_amplitude_ua=9.0, max_width_us=1000, width_step_us=20, max_channels_per_stim=64,
                max_pulses_per_channel_per_s=20.0, max_charge_per_run_nc=1_000_000.0),
}


def default_limits(kind: str, device_id: str | None = None) -> Policy:
    return Policy(id=device_id or f"{kind}-default", version="device", **DEFAULTS.get(kind, DEFAULTS["sim"]))
