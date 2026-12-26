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
| `max_charge_per_run_nc` | 5000 | Charge over one run, nC (2 × width × amplitude × channels ÷ 1000: both phases of a pulse count) |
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
| `CHANNELS` | A channel is blocked, out of range (of the policy or of the open device) or not a whole number, or there are too many in one pulse |
| `AMPLITUDE` | Amplitude is not in (0, limit] |
| `WIDTH` | Width is over the cap or not on the step |
| `RATE` | The same channel again sooner than the rate limit allows, or twice in one pulse, or the device clock is not a finite number |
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

`ctx.device.stim` goes through the same gate as `ctx.stim`. In one process that stops a mistake, not an attack: a
template is Python running beside the guard, and code that sets out to get around it can.

### Templates in a process of their own

A device agent runs each template in a separate process, and so does `cellenv run --isolate` or
`LocalRunner(isolate=True)`. That process has no device, guard, budget or audit log in it. It asks for a pulse
over a pipe, and the runner decides and records. The results, events and audit log are the same either way, and
`safety.isolated` in the manifest says which it was.

| | One process | Its own process |
| --- | --- | --- |
| Template reaches for the device object, or replaces `Guard.check` | Can stimulate past the limits | Finds neither |
| Template hangs or computes for minutes | A cancel waits for its next call | A cancel or an expired lease ends it at once, unless the device is in the middle of a call |
| Template crashes the interpreter | The run is closed by `cellenv recover` | `FAILED` with `TEMPLATE_CRASHED`, and the runner goes on |
| `CELLENV_*` environment variables (keys, tokens) | Readable | Not passed on |
| Template writes a file without saying where | Lands beside the results, or wherever the server was started | Lands in a scratch folder of its own, removed with the process |
| Template allocates far more memory than a run needs | The machine, the gateway and the other runs feel it | The run fails on its own limit; nothing else changes |
| Template prints a page of its own debugging | Goes into the lab's log | Stays with its process; the end of it is quoted if it crashes |

A template's process runs under limits on memory (4 GiB), open files (256), file size (8 GiB) and core dumps.
The process sets them on itself before the template is loaded, as hard limits, so the template cannot raise them
again, and never above what the agent itself was given. `LocalRunner(isolation_limits=Limits(...))` changes them.

Not every system sets every limit. Windows has none of this. macOS refuses to cap address space; a limit on the
heap is tried instead, and on the macOS this was checked on (26) that is refused too, so no memory limit applies
there. Where a limit cannot be set the run still goes ahead and the lab's log says which one was left to the
machine. `cellenv.isolation.unsupported_limits()` answers the same question without starting a run; the open
files, file size and core dump limits hold on every POSIX system tried.

The limits bound a mistake rather than stop an attacker: nothing here keeps a template off the network or away
from that user's files.

A cancel ends the template's process without running its `finally` blocks. Each call costs up to about a
millisecond more on the simulator, and starting the process a few tenths of a second.

It is not a sandbox. The template's process runs as the same operating-system user, so it can open that user's
files, look at that user's other processes, and open a device that any program of that user could open. With
`--isolate`, a file given with `-t` is never imported by the runner, but an installed template package is, so
installing one is a decision to trust it. Against code you do not trust at all, also give the agent its own user
or container.

`max_charge_per_culture_day_nc` holds across processes that share one ledger file: the cap is checked and the
charge recorded under a file lock. It is not shared between machines. A lab server sends one job at a time to a
culture, and each device agent keeps its own ledger.

## Audit log

Each admit and deny is appended to an `AuditLog`: `seq`, `prev` (hash of the previous entry), the record,
and `hash`. With a key (`CELLENV_AUDIT_KEY` on the server, `CELLENV_AGENT_AUDIT_KEY` on a device agent), each entry
is HMAC-signed and names its key in `key_id`. `verify_chain` returns the first bad entry; `cellenv show` and `cellenv-envelope verify` print it.

`stim` says a pulse was allowed. What the device did with it is a second entry, naming the pulse's `seq` as
`stim_seq`:

| After a `stim` | Means | In the manifest |
| --- | --- | --- |
| `stim_delivered` | The device returned. `t_s` is the delivery time it reported | `safety.delivered_charge_nc` |
| `stim_failed` | The device raised, with the error. It may have delivered part of the pulse | `safety.failed` |
| neither | The process stopped while the device had the pulse, so nobody can say | `safety.unconfirmed` |

`total_charge_nc` and every budget count what was admitted, in all three cases. A delivery is what the device's
own software reports; nothing here measures current at the electrode.

### When the process dies

Each entry is written to `audit.jsonl` before the pulse it admits reaches the device. If it cannot be written, the
pulse is not delivered. So a run that is killed leaves every pulse it let through on disk, and `cellenv recover`
turns the folder into a normal result: FAILED, `INTERRUPTED`, with an intact chain. A device agent does the same
when it starts, and sends the result to the server. A run that is still going is left alone.

Entries are handed to the operating system one by one and synced to disk when the run ends. They survive the
process, but a power cut can lose the last moments before it.

### Replacing a signing key

Put the new key in `CELLENV_AUDIT_KEY`, move the old one to `CELLENV_AUDIT_VERIFY_KEYS`, and restart the server. New
entries are signed with the new key, old ones are still checked with the old, and the lab's log records the change.
A replaced key only checks: an entry at the end of the lab's log that it signed is reported.

- Leave the old key out and verification says which key is missing. Nothing is lost, and adding it back is enough.
- Signing can start on a lab that has been running. `signed_from` says from which entry.
- Once a log is signed the server does not start without a key, because an unsigned entry after a signed one cannot be
  told from a forged one. If the key is lost, set a new one: the entries before it stay chained, and their signatures
  can no longer be checked.
- An agent that signs with its own key needs that key in the server's `CELLENV_AUDIT_VERIFY_KEYS`. Otherwise it is
  refused when it connects, before it stimulates anything.

These are shared secrets: whoever can check a signature can also make one. They show that an entry was written by
someone who had the key, not who.

### Cutting the log short

A chain cannot show that entries were cut from its end, so where it ends has to be recorded somewhere else.

- **One run.** The manifest's `audit_head` says where its log ends. `cellenv show`, the server and `cellenv-envelope
  verify` (with a `manifest.json` beside the log, or `--head`) compare the two. The manifest is not signed, so the
  server also compares with the head it wrote in the lab's own log when it accepted the result.
- **The lab's log.** Set `CELLENV_AUDIT_WITNESS` to a file outside the data folder, and the server appends the head of
  its log there after new entries. Entries that are cut, or a data folder put back to an earlier copy, then no longer
  match, and entries added later do not hide it. `cellenv-server audit verify` and the console's check compare the two.

A witness is worth as much as its place. On the same disk, whoever can rewrite the log can rewrite it too. Use a share
that another machine keeps, or a file the system only lets grow (`chattr +a` on Linux). It holds sequence numbers and
hashes, and nothing about the experiments. If it cannot be written the lab goes on, the check says so, and the next
line that is written covers the gap. An entry made just before both are lost may not have reached it.

Without a server, copy a run's `audit_head` somewhere the machine cannot rewrite.

See [examples/03_safety_envelope.py](https://github.com/cellenv/cellenv/blob/main/examples/03_safety_envelope.py) for all of this in thirty lines.
A way around any of these checks is a security issue: report it as [SECURITY.md](https://github.com/cellenv/cellenv/blob/main/SECURITY.md) describes.
