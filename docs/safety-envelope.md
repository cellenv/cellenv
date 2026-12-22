# Safety envelope

The envelope is the part of Cellenv that decides whether a stimulation may reach a living culture. It is its
own package, `cellenv-envelope`, with no dependencies beyond the standard library, so the same code runs in the
server, in each device agent and in `cellenv run`.

> The numbers in this page and in `examples/policies/` show the format. They are not validated safety limits.
> Set your own with your institution and your hardware vendor.

## Policy format

```json
{
 "spec": "cellenv-envelope/1",
 "id": "example-lab",
 "version": "2026-12",
 "max_amplitude_ua": 2.5,
 "max_charge_per_run_nc": 4000,
 "max_charge_per_culture_day_nc": 20000,
 "blocked_channels": [0, 7, 56, 63],
 "health_tiers": [[0.0, 0.0], [0.5, 0.5], [0.8, 1.0]]
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `channel_count` | 64 | Valid channels are 0 to `channel_count - 1` |
| `max_amplitude_ua` | 3.0 | Per-pulse amplitude, µA |
| `max_width_us`, `width_step_us` | 400, 20 | Pulse width cap and the step it must be a multiple of, µs |
| `max_channels_per_stim` | 8 | Channels in one pulse |
| `max_pulses_per_channel_per_s` | 20 | Rate limit per channel |
| `max_charge_per_run_nc` | 5000 | Charge over one run, nC (width × amplitude × channels) |
| `max_charge_per_culture_day_nc` | none | Charge per culture per day, across jobs and users |
| `blocked_channels` | [] | Never stimulated |
| `health_tiers` | [[0, 1]] | `[min_health, scale]` pairs: amplitude and charge limits are multiplied by the scale of the highest tier at or below the culture's health. A scale of 0 stops stimulation. A scale that falls as health rises is accepted with a warning |

Missing fields take the defaults; unknown fields are an error. The JSON Schema is [proto/v1/envelope.schema.json](https://github.com/cellenv/cellenv/blob/main/proto/v1/envelope.schema.json).

## Layers

The effective policy is the intersection of every layer that applies: device limits, lab policy, project
policy, the template's own envelope, then health scaling. For each limit the strictest value wins, and
blocked channels add up. `cellenv-envelope combine` and `Policy.intersect` do the same, and the server's
preflight reports which layer set each limit.

## Reason codes

| Code | Denied because |
| --- | --- |
| `CHANNELS` | A channel is blocked, out of range, or too many channels in one pulse |
| `AMPLITUDE` | Amplitude is not in (0, limit] |
| `WIDTH` | Width is over the cap or not on the step |
| `RATE` | The same channel again sooner than the rate limit allows |
| `RUN_BUDGET` | The run's charge would pass its budget |
| `CULTURE_BUDGET` | The culture's charge today would pass its budget |
| `HEALTH` | The culture's health is below every tier |

Codes are a stable contract: the console, agents and other tools switch on them.

## When checks run

1. **Submit (preflight).** If the template has a `plan`, the guard dry-runs it on a copy of the budgets. Any
   denial rejects the job before it is queued, with the step and reason.
2. **Every pulse.** `ctx.stim` calls `Guard.admit` before the device. A denial is recorded and raises
   `EnvelopeViolation`; the run ends as `FAILED` with `SAFETY_ENVELOPE`. On a server, the device agent checks
   again against its own limits, so a compromised server cannot widen them.

`ctx.device.stim` goes through the same gate as `ctx.stim`. This stops a mistake, not an attack: a template is
Python running in the same process as the guard, and code that sets out to get around it can. Run only templates
you trust, as you would any other code on the machine that controls the device.

`max_charge_per_culture_day_nc` holds across processes that share one ledger file: the cap is checked and the
charge recorded under a file lock. It is not shared between machines. A lab server sends one job at a time to a
culture, and each device agent keeps its own ledger.

## Audit log

Each admit and deny is appended to an `AuditLog`: `seq`, `prev` (hash of the previous entry), the record,
and `hash`. With a key (`CELLENV_AUDIT_KEY` on the server), each entry is HMAC-signed. `verify_chain` returns
the first bad entry; `cellenv show` and `cellenv-envelope verify` print it.

If the device raises on an admitted pulse, a `stim_failed` entry follows with the `seq` of the pulse
(`stim_seq`) and the error. The charge stays counted, because the device may have delivered part of it.

A chain cannot show that entries were cut from its end. The manifest's `audit_head` can, so `cellenv show`, the
server and `cellenv-envelope verify` (with a `manifest.json` beside the log, or `--head`) compare the two. The
manifest itself is not signed: someone who can rewrite both files, and has the key or finds the log unsigned,
can still make them agree. Where that matters, copy each run's `audit_head` somewhere the machine cannot rewrite,
and keep `CELLENV_AUDIT_KEY` out of the data folder.

See [examples/03_safety_envelope.py](https://github.com/cellenv/cellenv/blob/main/examples/03_safety_envelope.py) for all of this in thirty lines.
A way around any of these checks is a security issue: report it as [SECURITY.md](https://github.com/cellenv/cellenv/blob/main/SECURITY.md) describes.
