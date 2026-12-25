# cellenv-envelope/1

**Status:** stable for the `1` series. Version 1 does not change in a way that turns a conforming
implementation into a non-conforming one; anything else is version 2.

A safety envelope for electrical stimulation of living neural cultures: what a policy is, what it means to
admit or deny one stimulation, and how a run leaves a record that cannot be edited quietly.

This document is normative. "Must" and "must not" are requirements; "should" is a recommendation. The suite
in [`packages/cellenv-envelope/src/cellenv_envelope/conformance/`](../../packages/cellenv-envelope/src/cellenv_envelope/conformance) is the executable
half: an implementation conforms when it passes every
case. The Python package `cellenv-envelope` is the reference implementation and is checked against the same
suite in its own test run, so the two cannot drift apart.

Nothing here is a claim about biological safety. An envelope enforces the numbers it was given. Whether
those numbers are safe for a particular culture on particular hardware is a question for the people running
the experiment, their ethics approval and the hardware's own protections.

## 1. Why this is a specification and not just a library

Three things a lab needs are hard to get from a library alone.

- **A second implementation.** The envelope is the component you want running on the device too, where the
  language is whatever the vendor's SDK speaks. A specification lets that one be written and checked.
- **A record anybody can verify.** A reviewer should be able to check a run's audit log years later with a
  hash function and this document, with none of our code.
- **A citable definition.** "Amplitude was capped at 3 µA" is not a method. "Policy digest
  `9f2c…` under cellenv-envelope/1" is.

## 2. Pulse

A pulse is charge-balanced and biphasic: a cathodic phase, then an anodic phase of equal charge.

| Field | Type | Meaning |
|---|---|---|
| `width_us` | integer | Width of one phase, in microseconds |
| `amplitude_ua` | number | Amplitude of one phase, in microamperes |

Its charge is `2 × amplitude_ua × width_us ÷ 1000`, in nanocoulombs. Both phases count: a balanced pulse
moves charge twice, and a limit that counted one phase would be wrong by half.

## 3. Policy

A policy is plain data. Every field is a limit, and a field that is absent takes the default below.

| Field | Type | Default | Limit |
|---|---|---|---|
| `spec` | string | `cellenv-envelope/1` | Format identifier |
| `id` | string | `default` | Names this policy in records and reports |
| `version` | string | `1` | The lab's own version of this policy's contents |
| `channel_count` | integer | 64 | Channel numbers run `0` to `channel_count - 1` |
| `max_amplitude_ua` | number | 3.0 | Largest amplitude per phase |
| `max_width_us` | integer | 400 | Largest phase width |
| `width_step_us` | integer | 20 | Width must be a multiple of this |
| `max_channels_per_stim` | integer | 8 | Channels in one stimulation |
| `max_pulses_per_channel_per_s` | number | 20.0 | Rate per channel |
| `max_charge_per_run_nc` | number | 5000.0 | Cumulative charge in one run |
| `max_charge_per_culture_day_nc` | number or null | null | Cumulative charge on one culture in a day, across runs, jobs and people |
| `blocked_channels` | array of integers | `[]` | Channels this policy refuses outright |
| `health_tiers` | array of `[min_health, scale]` | `[[0.0, 1.0]]` | Scaling by culture health, section 5; both values in 0..1 |

An implementation must reject a policy whose `spec` it does not know, and must reject a policy carrying a
field it does not know rather than ignoring it. A limit it silently drops is a limit the lab believes is in
force.

### 3.1 Digest

The digest is the SHA-256, in lowercase hexadecimal, of the policy's canonical JSON: every field present
including defaults, `blocked_channels` ascending, `health_tiers` as arrays, keys sorted, no whitespace, and
numbers in their shortest form that round-trips (what `JSON.stringify` and Python's `repr` both produce).

The digest is how a record says which limits were in force. Two policies with the same digest are the same
policy; a policy whose digest is not in the record cannot be shown to have applied.

### 3.2 Intersection

Policies stack: a device's limits, the lab's policy, a project's, a template's. Intersection combines two
into the strictest of the two, and implementations must compose them this way:

| Field | Combined as |
|---|---|
| `channel_count`, `max_amplitude_ua`, `max_width_us`, `max_channels_per_stim`, `max_pulses_per_channel_per_s`, `max_charge_per_run_nc` | the smaller |
| `max_charge_per_culture_day_nc` | the smaller; `null` means "no opinion", so a set value wins over `null` |
| `width_step_us` | the least common multiple, since a width must satisfy both steps |
| `blocked_channels` | the union |
| `health_tiers` | at every threshold either side names, the smaller of the two scales there (section 5) |
| `id`, `version` | `"a&b"`, so a report can say what was combined |

Intersection is commutative and associative in its limits, and the result is never wider than either input.
This is the property that makes a stack safe to assemble in any order, and it is the one a lab is relying on
when it adds a policy expecting it can only narrow things.

## 4. Decision

Every stimulation produces a decision: allowed, or denied with one of these codes.

| Code | Denied because |
|---|---|
| `OK` | Not a denial; the decision is allow |
| `CHANNELS` | No channels, too many, out of range, or blocked by policy |
| `AMPLITUDE` | Amplitude outside `(0, max_amplitude_ua]` |
| `WIDTH` | Width outside `(0, max_width_us]`, or not a multiple of `width_step_us` |
| `RATE` | This channel was stimulated too recently |
| `RUN_BUDGET` | This pulse would take the run over `max_charge_per_run_nc` |
| `CULTURE_BUDGET` | This pulse would take the culture over its daily charge |
| `HEALTH` | Health is below every tier, so no amplitude is permitted |

The codes are the contract. User interfaces, gateways and device agents switch on them, so an
implementation must not invent a code outside this list for version 1, and must not reuse one of these for
something else. The human-readable reason that travels with a decision is not part of the contract, and
should say the number that failed and the limit it failed against.

Order matters where a stimulation breaks more than one limit: implementations must check health, then
channels, then amplitude, then width, then rate, then the run budget, then the culture budget, and report
the first failure. A caller fixing one problem at a time should not see the reported cause move about.

## 5. Health tiers

A culture's health score runs from 0 to 1. `health_tiers` is a list of `[min_health, scale]`; the scale in
force is the one belonging to the highest threshold that the health score reaches. Below every threshold the
scale is 0, and a stimulation is denied with `HEALTH`.

The scale multiplies `max_amplitude_ua`, `max_charge_per_run_nc` and `max_charge_per_culture_day_nc`. It
does not touch widths, channels or rates: those are properties of the hardware and the experiment, not of
how well the culture is doing.

Both numbers in a tier are between 0 and 1 inclusive, and a threshold appears at most once. A scale above 1
must be rejected: it would multiply `max_amplitude_ua` upward, so a policy stating a 3 µA ceiling could
admit 25 µA while the file an operator reviews still said 3. Scaling may only tighten.

A list whose scales *fall* as health rises is accepted, and means the opposite of what tiers are for. An
implementation may warn about it; this version does not refuse it, because the ordering that reads as
backwards for a culture's health is not always backwards for another quantity a lab maps onto the same
field.

The policy in force at a health score is the scaled policy, and it has a digest of its own. A record must
carry the health score it was admitted under, because the scaled policy is the one that applied.

## 6. The guard

A guard holds the state that a single policy check cannot: what has been stimulated, when, and how much
charge has gone through. It is the single gate a stimulation passes.

- `check(t_s, channels, pulse)` returns a decision and changes nothing.
- `admit(t_s, channels, pulse)` decides, records, and on a denial refuses: it must not be possible for a
  caller to deliver a stimulation the guard denied. In the reference implementation `admit` raises on a
  denial; an implementation in another language may return an error instead, but silently returning a
  decision the caller can ignore does not conform.
- `preflight(schedule)` runs a planned schedule through a copy, changing nothing, and returns the first
  denial with the step that caused it. A planner must evaluate the **worst case** its parameters allow, not
  a typical run: a closed-loop template whose stimulation count depends on what it observes must preflight
  the largest count it could reach.

Charge accounting: a stimulation on *n* channels costs *n* × the pulse's charge. Rate is per channel: a
channel may be stimulated again only `1 ÷ max_pulses_per_channel_per_s` seconds after its last stimulation.

Both ends enforce. A gateway checking a job before it is queued is a courtesy to the user; the device agent
checking each pulse is the thing that makes the limit real. An implementation that only checks up front
does not conform.

## 7. Audit log

A run's record is an append-only list of entries. Each entry carries the hash of the one before it, so an
edit, a deletion or a reordering anywhere breaks the chain from that point on.

An entry's body is its fields except `hash` and `sig`:

- `seq` — its position, counting from 0
- `prev` — the previous entry's `hash`, or 64 zeros for the first
- `kind` — `open`, `stim`, `deny`, or an application's own kind
- the record's own fields

`hash` is the SHA-256, lowercase hexadecimal, of the body's canonical JSON (section 3.1). With a key, `sig`
is the HMAC-SHA-256 of the `hash`'s hexadecimal text.

A signed entry may carry `key_id` in its body, naming the key that signed it. A log can then be checked after a
key was replaced: a verifier holding several keys uses the one an entry names, and one that lacks it can say which
is missing. The name is opaque. Because it is part of the body, an entry that has `key_id` and no `sig` has lost its
signature, and a verifier should report it even without a key.

Verification walks the entries: for each, `seq` must equal its index, `prev` must equal the previous
`hash`, and the body must hash to `hash`. The result is the index of the first bad entry, or nothing if the
chain is intact. A verifier must report *where* the chain broke, not just that it did.

What the chain gives you is narrow and worth being exact about. It shows that a log has not been edited
since it was written, and it does not show that what was written was true. A signed chain shows which key
wrote it. Neither is a claim that the stimulation was safe.

A run must record at least: an `open` entry carrying the culture, the health score and the policy's id,
version and digest; a `stim` entry for every delivered stimulation; and a `deny` entry for every refusal,
with its code. Denials are the interesting half of the record, and a log that keeps only what succeeded
cannot answer the question a reviewer actually asks.

## 8. Conformance

An implementation conforms to `cellenv-envelope/1` when it passes every case in the suite
([`packages/cellenv-envelope/src/cellenv_envelope/conformance/`](../../packages/cellenv-envelope/src/cellenv_envelope/conformance), which ships inside
the `cellenv-envelope` package).
Each case is JSON, so a suite runner can be written in any language; the reference runner is
`cellenv-envelope conformance`, and `cellenv-envelope conformance --list` prints what the suite covers.

Case kinds: `policy_digest`, `intersect`, `scaled`, `check`, `session`, `audit_verify`. Each carries its
inputs and the result required of a conforming implementation.

Claiming conformance means stating the version of the suite you passed. The suite grows: new cases pin
behaviour this document already required but did not test, and that is not a change to version 1.

## 9. Out of scope

Deliberately not part of this specification, and not planned for it: scheduling, queueing and who may run
what; multi-tenancy, quotas and billing; device discovery; experiment templates; data formats for
recordings. An envelope that grew those would be a platform, and a platform is harder to implement twice.
