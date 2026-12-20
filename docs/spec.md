# The envelope is a specification

`cellenv-envelope/1` is a published format with a conformance suite, not only a Python package. The
normative document is
[spec/cellenv-envelope-1/SPEC.md](https://github.com/cellenv/cellenv/blob/main/spec/cellenv-envelope-1/SPEC.md);
this page says why it exists and how to use it.

## Why

Three things a lab needs are hard to get from a library alone.

**A second implementation.** The envelope is the component you want running on the device too, and the
device speaks whatever language its SDK speaks. A specification lets that one be written, and a suite lets
it be checked rather than trusted.

**A record anybody can verify.** A reviewer should be able to take a run's audit log years from now and
check it with a hash function and the document, using none of this project's code. That is the difference
between provenance and a log file.

**A citable definition.** "Amplitude was capped at 3 µA" is not a method section. "Policy digest `9f2c…`
under `cellenv-envelope/1`" is, and it survives a version bump of anything else.

## Running the suite

```bash
cellenv-envelope conformance            # 54 cases against this implementation
cellenv-envelope conformance --list     # what each case is for
cellenv-envelope conformance --suite path/to/cases
```

The suite ships inside the `cellenv-envelope` package, so it runs from an install and not only from a
checkout. The reference implementation is checked against it in its own test run, so the document and the
code cannot drift apart without a test going red.

## What the cases cover

| Kind | What it pins |
|---|---|
| `policy_digest` | The canonical form of a policy and the digest that names it in a record |
| `policy_reject` | A policy with an unknown spec or an unknown field must be refused, not read past |
| `intersect` | Stacking: the strictest limit wins, widths take the least common multiple, blocked channels union, order does not matter |
| `scaled` | Health tiers scale amplitude and charge, and nothing else |
| `check` | One stimulation against one policy, including which limit is reported when several fail |
| `session` | State a policy cannot hold: per-channel rate, run charge, the culture's daily charge, and that a denied pulse neither spends budget nor starts a clock |
| `audit_verify` | What the hash chain catches (edits, deletions, renumbering, reordering, forged signatures) and where it says the break is |

Writing an implementation in another language means porting the runner, about a hundred lines, not the
cases. [`conformance.py`](https://github.com/cellenv/cellenv/blob/main/packages/cellenv-envelope/src/cellenv_envelope/conformance.py)
is the reference one.

## What it does not cover

An envelope decides whether one stimulation may happen and records what it decided. Scheduling, queueing,
who may run what, multi-tenancy, quotas, billing, device discovery, templates and recording formats are all
outside it, and version 1 will not grow them. A specification that two people can implement has to stay
small enough to implement twice.

That boundary is also where this project stops. The lab server here runs one lab: a queue, devices,
cultures, people and policy approvals, in one process. Multi-tenant hosting, usage metering and billing are
not features this repository is missing, they are features it declines
([architecture.md](architecture.md)).

!!! warning "What conformance is not"

    Passing the suite means an implementation enforces the numbers it was given and records what it did. It
    is not a statement that those numbers are safe for a culture, that the hardware behaved, or that the
    experiment was sound. Biological safety is a question for the people running the experiment, their
    ethics approval and the hardware's own protections.
