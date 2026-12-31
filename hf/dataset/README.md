---
license: cc-by-4.0
pretty_name: Cellenv simulator runs
language: [en]
tags:
  - neuroscience
  - organoid-intelligence
  - multi-electrode-array
  - simulated
  - synthetic
size_categories: [1K<n<10K]
configs:
  - config_name: runs
    data_files: data/runs.jsonl
    default: true
  - config_name: trials
    data_files: data/trials.jsonl
  - config_name: control
    data_files: data/control.jsonl
---

# Cellenv simulator runs

Every built-in [Cellenv](https://github.com/cellenv/cellenv) template run on the built-in simulator over a grid of
parameters and 8 seeds: 120 runs, 2,160 stimulus trials and 1,600 rows sampled from closed-loop control. Use it to test analysis code, compare against
your own Cellenv results, or see what the result format looks like before you have hardware.

**This is synthetic data.** The simulator (`cellenv-poisson-grid/1`) is a 64-channel Poisson spiking grid
whose rates rise around stimulated channels. It is not a model of real neurons and nothing here was recorded
from living cells. Do not draw biological conclusions from it.

## Files

| Config | File | One row per | Columns |
| --- | --- | --- | --- |
| `runs` | `data/runs.jsonl` | run | `run_id`, `template`, `template_version`, `config`, `seed`, `params` (JSON), `state`, `summary` (JSON, the template's result), `simulated` |
| `trials` | `data/trials.jsonl` | `stim_response` trial | `run_id`, `i` (trial index), `t_s` (end of the response window, in seconds since the session started), `spikes` (total in that window), `counts` (JSON list, per channel), `kind` |
| `control` | `data/control.jsonl` | every second `activity_clamp` control window (100 of the 200 in a run) | `run_id`, `i` (window index), `t_s` (end of the window), `spikes` (counted on the sense channels in that window), `pulses` (delivered so far in the run), `kind` |

`stats.json` records the Cellenv version, row counts and a SHA-256 for each file.

```python
from datasets import load_dataset
runs = load_dataset("cellenv/sim-runs", "runs", split="train")
trials = load_dataset("cellenv/sim-runs", "trials", split="train")
control = load_dataset("cellenv/sim-runs", "control", split="train")
```

A closed-loop run is the interesting one to look at: `control` follows activity
through the run, with `pulses` showing how much of the run's allowance the loop
has spent. The template reports every second window here, so a pulse and the low count that caused it are not always
both in the table; the run's `summary` counts all 200. The envelope checked the **worst case** before the run started, not what the loop ended up
doing.

**Runs that share a seed are not independent.** The seed fixes the simulated culture and its spike noise together, so
two runs with one seed repeat part of each other's noise: some first trials are identical. Compare across seeds, or
use [`cellenv/sim-evoked`](https://huggingface.co/datasets/cellenv/sim-evoked), where every run has noise of its own.

## How it was made

`hf/dataset/generate.py` in the Cellenv repository, deterministic for a given Cellenv version
(`generate.py --check` builds twice and compares bytes). Grid: `baseline` at 10 and 30 s; `stim_response` on
1, 2 and 4 channels at 0.5, 1.5 and 2.5 µA, 30 trials; `reservoir_features` with spatial and rate encoding of
four 4-element inputs; `activity_clamp` holding 2 and 5 spikes per 100 ms window for 20 s. Every run passed
its template's safety envelope.

## License

CC-BY-4.0. Code that produced it: Apache-2.0 ([NOTICE](https://github.com/cellenv/cellenv/blob/main/NOTICE)). Cite the repository ([CITATION.cff](https://github.com/cellenv/cellenv/blob/main/CITATION.cff)).

To credit the data, copy this line, and add what you changed if you changed anything:

> Data: [cellenv/sim-runs](https://huggingface.co/datasets/cellenv/sim-runs) by the Cellenv project,
> [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). Simulated data.
