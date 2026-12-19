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
---

# Cellenv simulator runs

Every built-in [Cellenv](https://github.com/cellenv/cellenv) template run on the built-in simulator over a grid of
parameters and 8 seeds: 104 runs and 2,160 stimulus trials. Use it to test analysis code, compare against your
own Cellenv results, or see what the result format looks like before you have hardware.

**This is synthetic data.** The simulator (`cellenv-poisson-grid/1`) is a 64-channel Poisson spiking grid
whose rates rise around stimulated channels. It is not a model of real neurons and nothing here was recorded
from living cells. Do not draw biological conclusions from it.

## Files

| Config | File | One row per | Columns |
| --- | --- | --- | --- |
| `runs` | `data/runs.jsonl` | run | `run_id`, `template`, `template_version`, `config`, `seed`, `params` (JSON), `state`, `summary` (JSON, the template's result), `simulated` |
| `trials` | `data/trials.jsonl` | `stim_response` trial | `run_id`, `i` (trial index), `t_s` (time since session start), `spikes` (total in the response window), `counts` (JSON list, per channel), `kind` |

`stats.json` records the Cellenv version, row counts and a SHA-256 for each file.

```python
from datasets import load_dataset
runs = load_dataset("cellenv/sim-runs", "runs", split="train")
trials = load_dataset("cellenv/sim-runs", "trials", split="train")
```

## How it was made

`hf/dataset/generate.py` in the Cellenv repository, deterministic for a given Cellenv version
(`generate.py --check` builds twice and compares bytes). Grid: `baseline` at 10 and 30 s; `stim_response` on
1, 2 and 4 channels at 0.5, 1.5 and 2.5 µA, 30 trials; `reservoir_features` with spatial and rate encoding of
four 4-element inputs. Every run passed the default safety envelope.

## License

CC-BY-4.0. Code that produced it: Apache-2.0. Cite the repository ([CITATION.cff](https://github.com/cellenv/cellenv/blob/main/CITATION.cff)).
