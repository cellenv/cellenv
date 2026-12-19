"""Device default limits: the first layer of every policy stack.

These numbers are a deliberately plain placeholder, not any particular device's limits. Cellenv does not
ship a vendor's figures: a number copied from a datasheet goes stale, and a stale number in this position
reads as a safety claim. A lab sets the real limits on the device record (`cellenv-server device add`, then
its limits) or in a policy file, and the envelope intersects them with everything above.

So a device kind with no declared limits gets this profile, whatever it is called. Narrow it; never widen it
and call it a device's limit.
"""
from cellenv.envelope import Policy

PLACEHOLDER = dict(max_amplitude_ua=9.0, max_width_us=1000, width_step_us=20, max_channels_per_stim=64,
                   max_pulses_per_channel_per_s=20.0, max_charge_per_run_nc=1_000_000.0)


def default_limits(kind: str, device_id: str | None = None) -> Policy:
    """The placeholder profile, named after the device kind so a report says where it came from."""
    return Policy(id=device_id or f"{kind}-default", version="device", **PLACEHOLDER)
