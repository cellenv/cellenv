# Contributing

## Getting started

```bash
make setup
make verify        # the gate every pull request must pass (see docs/vnv.md)
```

## Sign your commits (DCO)

This project uses the [Developer Certificate of Origin 1.1](https://developercertificate.org/) instead of a CLA.
Every commit needs a `Signed-off-by` line (`git commit -s`). By signing off you confirm you have the right to submit
the change under the Apache License 2.0. The same applies to code written with AI tools: you are responsible for it.

## What a change must include

- Tests for new behavior, and a line in the traceability table in `docs/vnv.md` when it implements a design requirement.
- Safety changes (anything in `cellenv-envelope`, the Guard, policy stacking or the audit chain) need a test that fails
  without the change, and two approvals.
- Changes to `proto/v1` go through `scripts/gen_proto.py`; `make proto-check` must pass.
- New dependencies follow the policy in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and update that file.
- Vendor code: never copy code, documentation or examples from a vendor SDK (cl-sdk included). Write against the
  public API only. `make license` checks that `cl` is imported only in the CL adapter.

## Pull requests

- One topic per pull request; commit subjects as `<area>: <summary>`, for example `envelope: name the layer in RATE`.
- Documentation may be Korean or English; keep the README sections in both.

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
