# What is frozen, and what happens when it has to change

This page is the project's promise about breaking changes, and the rules the maintainers follow. It is
checked rather than only stated: `make contracts` compares the code against
[`contracts/v1.json`](https://github.com/cellenv/cellenv/blob/main/contracts/v1.json) on every run of
`make verify` and in CI, and a change that would break a caller fails the build.

## The frozen surfaces

| Surface | Where | Frozen as |
|---|---|---|
| Wire contracts | `proto/v1/*.schema.json` | `cellenv-job/1`, `cellenv-result/1`, agent messages v1 |
| Policy format | `spec/cellenv-envelope-1/SPEC.md` | `cellenv-envelope/1`, with its [conformance suite](spec.md) |
| Reason codes | `cellenv_envelope.decision.CODES` | The eight codes a caller may switch on |
| Public Python API | the modules listed in `scripts/check_contracts.py` | Names, classes, methods and parameter lists |
| HTTP API | `/api/v1` | Paths, request and response fields |

One thing the table does not freeze is the set of error codes the lab server returns with a refusal. The
eight reason codes above are the envelope's, the ones a caller may switch on; the server's own `code` on an
HTTP error (`DECLARATION_REQUIRED`, `STUDY_MISMATCH`, `VALIDATION_REQUIRED` and the rest) names why a
request was turned away, and a minor release may add one. **A client handles a code it does not know by the
HTTP status**, and shows the server's message; it must not treat an unknown code as a failure of its own.
A preflight (`POST /api/v1/jobs:validate`) answers `200` even for a run that would be refused and carries
the same codes in `denied` and `checks`; there, `allowed` is what a client goes by, not the status.

Anything else is internal, whatever it looks like from outside: a module not on that list, a name starting
with `_`, the SQLite schema, the console's internals, `research/`, and the exact wording of a decision's
human-readable reason. Depend on those and a patch release may move them.

## What counts as breaking

A change is breaking when code written against the recorded surface stops working:

- taking something away: a schema, a property, a module, a name, a method, a parameter, a reason code
- changing what something is: a property's type, a parameter's name or position, a code's meaning
- demanding more: a property or parameter that was optional becoming required
- narrowing what is accepted: removing a value an enum used to allow

These are not breaking, and need no notice: a new optional property, a new name, a new reason code **in a
new major version of the format**, a new parameter with a default, a bug fix that makes behaviour match
what this documentation already said.

One case deserves naming because it looks additive and is not. **Narrowing a limit's meaning, or adding a
check, can turn a stimulation that used to be admitted into one that is denied.** That is a change to the
answer, not to the shape of the call. It is allowed in a minor release — a safety check that was missing is
a bug — but it goes in the changelog under its own heading, with the reason, because a lab's runs may stop
working and they are owed an explanation rather than a silent fix.

## The notice period

Inside major version 1, a breaking change to a frozen surface is made in three steps.

1. **Announce.** The replacement ships, the old form keeps working, and the changelog says both. Using the
   old form warns: a `DeprecationWarning` in Python, a `Deprecation` header on an HTTP response, a field in
   the agent's `hello` reply. The entry is recorded in `contracts/v1.json` under `deprecated`, with the
   version it was announced in and the version after which it may go.
2. **Wait.** At least two minor releases, and at least 90 days from the release that announced it, whichever
   is longer. For a wire contract, long enough that a lab can upgrade a device agent on its own schedule —
   devices in a lab are not upgraded the week a release lands.
3. **Remove.** Only in a major release, never in a minor or patch one.

Version 0.x is before all of this: while the version starts with a zero, a minor release may break anything,
and the changelog says what. The freeze takes effect with `v1.0.0`, and the contracts file is already
recorded so that the surface being frozen is a matter of record rather than of memory.

## Versions

Every package in this repository shares one version ([GOVERNANCE.md](https://github.com/cellenv/cellenv/blob/main/GOVERNANCE.md)),
so a lab can state one number. The format identifiers are versioned separately and deliberately: a policy
written for `cellenv-envelope/1` is readable by any `1.x` of the software, and a `2` would be a new format
that an implementation declares support for, not a silent change under the same name.

A result package records the format it was written in and the version of the software that wrote it, so a
file from an older release stays readable and says what it came from. Reading an older result format is
support we keep; writing one is not.

## For maintainers

`make contracts` fails on a breaking change. If the change is right and the notice period has been
followed, record it: `uv run python scripts/check_contracts.py --update` rewrites `contracts/v1.json`, and
the diff of that file is what a reviewer reads. Updating it to silence the check is the one thing this
whole page exists to prevent, so a pull request that touches it explains why in its description, and
safety-relevant surfaces need the second approval that [GOVERNANCE.md](https://github.com/cellenv/cellenv/blob/main/GOVERNANCE.md)
already requires.

To announce a deprecation, add an entry to the `deprecated` list in that file:

```json
{ "what": "cellenv_envelope.Guard.check(t_s=...)", "replacement": "Guard.check(at=...)",
  "since": "1.2.0", "remove_after": "1.4.0", "announced": "2027-03-01" }
```
