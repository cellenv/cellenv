# Getting started

This walks from install to a run on the simulator, a rejected run, your own template, and a lab server.
About ten minutes. No hardware needed.

## 1. Install

`v0.1.0` has not been released, so the packages are not on PyPI yet. Until they are, work from a checkout:

```bash
git clone https://github.com/cellenv/cellenv && cd cellenv
uv sync --all-packages
uv run cellenv doctor
```

Once `v0.1.0` is out, this is the whole install, and you can drop the `uv run` prefix everywhere below:

```bash
python -m venv .venv && source .venv/bin/activate     # Python 3.11 or newer
pip install cellenv
cellenv doctor
```

`doctor` prints one line per check. `--` lines are optional parts that are not installed.

## 2. Run a template on the simulator

```bash
cellenv templates
cellenv schema stim_response          # parameters, their limits, and the template's own envelope
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
```

The run prints its state, job id, output folder and a summary. Every run writes a result package to
`cellenv-runs/<template>-<job id>/` (change it with `--out` or `CELLENV_RUNS_DIR`):

| File | Contents |
| --- | --- |
| `manifest.json` | Format `cellenv-result/1`: template and version, parameters, device, policy digest, charge, file hashes |
| `cellenv_result.json` | State, error, and the template's summary |
| `baseline_pre.json`, `baseline_post.json` | Spontaneous activity before and after (`baseline_s`) |
| `events.jsonl` | Progress and per-trial events, as emitted |
| `stim_ledger.jsonl` | Every delivered pulse |
| `audit.jsonl` | Hash-chained log of every admitted and denied pulse |

```bash
cellenv runs
cellenv show <job id>     # first characters are enough
```

`--seed` makes simulator runs reproducible. The simulator is a Poisson spiking grid of 64 channels
(`cellenv-poisson-grid/1`) whose rates rise around stimulated channels; it is for exercising code, not for
science.

## 3. See the safety envelope work

```bash
cellenv run stim_response -P 'channels=[27]' -P amplitude_ua=9
# invalid parameters for stim_response:
#   amplitude_ua: Input should be less than or equal to 3
```

That one is caught by the template's parameter model. Policies go further: they come from the lab, a project,
the template and the device, and the strictest value of each limit wins.

```bash
cellenv run stim_response -P 'channels=[0,1]' --policy examples/policies/lab-policy.example.json
# rejected before running: SAFETY_ENVELOPE: CHANNELS: ... [0]
cellenv run stim_response -P 'channels=[27,28]' -P amplitude_ua=2 --policy examples/policies/lab-policy.example.json --health 0.6
```

At health 0.6 the example policy halves the amplitude and charge limits, so the second run is rejected too.
Read [Safety envelope](safety-envelope.md) for the policy format and the reason codes.

## 4. Write your own template

Copy [examples/02_custom_template.py](https://github.com/cellenv/cellenv/blob/main/examples/02_custom_template.py) and run it:

```bash
cellenv run paired_pulse -t examples/02_custom_template.py -P 'channels=[10]'
```

[Writing templates](writing-templates.md) covers parameters, `plan`, events, cancellation and packaging.

## 5. Run a lab server

```bash
pip install cellenv-server
cellenv-server                        # http://127.0.0.1:8700: API, console, built-in simulator sim-01
```

In another terminal:

```bash
cellenv login http://127.0.0.1:8700
cellenv check stim_response -P 'channels=[27,28]'
cellenv submit stim_response -P 'channels=[27,28]' --device sim-01 --wait
cellenv jobs
python examples/04_server_client.py   # the same from Python
```

The server keeps jobs, cultures and policies in SQLite under `cellenv-data/`, and a real device joins through
an agent that connects out to the server. Operations: [ops/operations.md](ops/operations.md).

## Next

- [Concepts](concepts.md): templates, backends, envelopes, results, the server and agents.
- [CLI reference](cli.md)
- [Writing backends](writing-backends.md): connect new hardware.
