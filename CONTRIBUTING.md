# Contributing

[English](CONTRIBUTING.md) | [한국어](CONTRIBUTING.ko.md)

Thank you for helping. Bug reports, new templates, device adapters, docs and translations are all welcome.
Questions and ideas go to [Discussions](https://github.com/SVAbel/cellenv/discussions) or an issue.

## Set up

You need [uv](https://docs.astral.sh/uv/), Python 3.11 or later, and Node 24 for the console.

```bash
git clone https://github.com/SVAbel/cellenv && cd cellenv
make setup         # uv sync + npm install
make verify        # the gate every pull request must pass (see docs/vnv.md)
```

| Command | What it does |
|---|---|
| `make test` | Python tests and the console type check |
| `make lint` | ruff |
| `make examples` | run everything in `examples/` |
| `make e2e` | `stim_response` on the built-in simulator, then verify the audit chain |
| `make e2e-cl` | the same template through the CL adapter on Cortical Labs' cl-sdk simulator (optional install) |
| `make dist-smoke` | build the wheels, install them in a fresh venv, run the quickstart, the examples and the server |
| `make server` / `make console` | API on :8700 and the console dev server on :5173 (two terminals) |
| `make agent TOKEN=...` | a simulated device agent (token from `cellenv-server device add <name>`) |
| `make start` | build the console and serve API + console on :8700, as an install would |
| `make image` / `make up` | container image and compose |
| `make proto` | regenerate `proto/v1` from the code |
| `make versions` | check that every package has the same version |

## Sign your commits (DCO)

This project uses the [Developer Certificate of Origin 1.1](https://developercertificate.org/) instead of a CLA.
Every commit needs a `Signed-off-by` line (`git commit -s`); a check on each pull request enforces it. By signing off
you confirm you have the right to submit the change under the Apache License 2.0. The same applies to code written
with AI tools: you are responsible for it.

## What a change must include

- Tests for new behavior, and a line in the traceability table in `docs/vnv.md` when it implements a requirement.
- Safety changes (anything in `cellenv-envelope`, the Guard, policy stacking or the audit chain) need a test that fails
  without the change, and two approvals ([GOVERNANCE.md](GOVERNANCE.md)).
- Changes to `proto/v1` go through `scripts/gen_proto.py`; `make proto-check` must pass.
- New dependencies follow the policy in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and update that file.
- Vendor code: never copy code, documentation or examples from a vendor SDK (cl-sdk included). Write against the
  public API only. `make license` checks that `cl` is imported only in the CL adapter.
- A line under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for anything a user would notice.

New experiments and devices: [docs/writing-templates.md](docs/writing-templates.md) and
[docs/writing-backends.md](docs/writing-backends.md). A template or backend can live in its own package and register
through an entry point, so it does not have to be merged here.

## Pull requests

- One topic per pull request; commit subjects as `<area>: <summary>`, for example `envelope: name the layer in RATE`.
- Documentation may be Korean or English; keep the README sections in both.

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
