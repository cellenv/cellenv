# Cellenv documentation

Cellenv runs experiments on cultured neurons behind a safety envelope: every stimulus is checked against the
limits in force before it reaches a culture, and every run leaves a record that can be verified afterwards.
The same experiment runs on the built-in simulator, on hardware through an adapter you write
([writing-backends.md](writing-backends.md)), and through a lab server.

All four packages are on PyPI from `v0.1.0`. To work on Cellenv itself, use a checkout:
`git clone https://github.com/cellenv/cellenv && cd cellenv && uv sync --all-packages`, then prefix the
commands with `uv run`.

```bash
pip install cellenv
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
cellenv show <run id>      # summary, the policy in force, the charge spent, and the audit chain
```

No hardware is needed for any page here: the simulator ships with the package.

## Pages

| Page | For |
| --- | --- |
| [Getting started](getting-started.md) | Install, first run, a rejected run, your own template, a lab server |
| [Concepts](concepts.md) | Templates, backends, the envelope, result packages, server and agents |
| [Safety envelope](safety-envelope.md) | Policy format, layers, reason codes, the audit log |
| [The specification](spec.md) | `cellenv-envelope/1` as a published format, and its conformance suite |
| [Compatibility](compatibility.md) | What is frozen, what counts as breaking, and the notice period |
| [Verifying a release](release/verifying.md) | Checking a signature and reading the SBOM, before installing |
| [A lab on your machine](lab-stack.md) | Gateway, device agent and a checked end-to-end run, in Docker |
| [Writing templates](writing-templates.md) | Your own experiments, tested and packaged |
| [Writing backends](writing-backends.md) | Connecting new hardware, in its own package |
| [CLI reference](cli.md) | Every command and option |
| [API reference](api/cellenv-envelope.md) | Generated from the code: the envelope, the SDK, the protocol |
| [Example notebooks](https://github.com/cellenv/cellenv/blob/main/examples/notebooks/) | Plotting a result package, and a closed loop with the limits around it |
| [Architecture](architecture.md) (Korean) | Repository layout and design decisions |
| [Operations](ops/operations.md) (Korean) | Running the lab server: config, data, backups, upgrades, security, and which software a run was carried out under |
| [V&V](vnv.md) (Korean) | How the project is verified |
| [Release](release/publishing.md) (Korean) | How a release is published: PyPI, GitHub, containers, Hugging Face |

## Try it without installing

The [envelope playground](https://huggingface.co/spaces/cellenv/envelope-playground) runs the real
`cellenv-envelope` package in your browser: stack policies, plan a stimulation, see each check with the layer
that set it, and tamper with the audit log to watch the chain break.

## Safety

The limits in this documentation and in `examples/` are **format examples, not validated safety limits**. Real
limits come from an ethics board, the device vendor, or a researcher's judgement. A way around any check in
the envelope is a security issue: report it as
[SECURITY.md](https://github.com/cellenv/cellenv/blob/main/SECURITY.md) says, not as a public issue.

Cellenv has been validated on its simulator only: compatibility with physical hardware, accuracy, reliability
and biological safety are not established, and it is not for clinical use. Before using it with hardware or
biological material, read
[DISCLAIMER.md](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.md)
([한국어](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.ko.md)).
