# cellenv

Vendor-neutral experiment templates, runner and CLI for cultured-neuron hardware. Write an experiment once and run it
on the built-in simulator or on any device that has a Cellenv backend. Every stimulation passes through the
[cellenv-envelope](https://pypi.org/project/cellenv-envelope/) safety envelope.


> Pre-release: `v0.1.0` is not on PyPI yet. Until it is, install from a checkout of
> [the repository](https://github.com/cellenv/cellenv) with `uv sync --all-packages`.

```bash
pip install cellenv
cellenv doctor
cellenv templates
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
cellenv show <job id>
```

Your own templates: `cellenv run my_protocol -t my_protocol.py`, or ship them in a package under the
`cellenv.templates` entry point. Docs and examples: https://github.com/cellenv/cellenv

Part of [Cellenv](https://github.com/cellenv/cellenv). Apache-2.0. Not a medical device.
