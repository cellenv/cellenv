---
license: cc-by-4.0
pretty_name: Cellenv simulated evoked responses
language: [en]
task_categories:
  - tabular-regression
tags:
  - neuroscience
  - organoid-intelligence
  - multi-electrode-array
  - simulated
  - synthetic
size_categories: [1K<n<10K]
configs:
  - config_name: trials
    default: true
    data_files:
      - split: train
        path: data/train.jsonl
      - split: validation
        path: data/validation.jsonl
      - split: test
        path: data/test.jsonl
  - config_name: cultures
    data_files: data/cultures.jsonl
---

# Cellenv simulated evoked responses

Which electrodes fire, and how much, after one pulse? 7,680 stimulation trials on 24 simulated cultures, split by
culture (16 train, 4 validation, 4 test), so a model is tested on cultures and stimuli it has not seen.
[`cellenv/sim-evoked-baseline`](https://huggingface.co/cellenv/sim-evoked-baseline) is a reference model for it.

**This is synthetic data.** The simulator (`cellenv-poisson-grid/1`) is an 8x8 grid of independent Poisson electrodes
whose rates rise around the stimulated ones. It is not a model of real neurons and nothing here was recorded
from living cells. Use it to develop and test an analysis whose right answer is known, not to learn about biology.

## Files

`trials` (`data/train.jsonl`, `data/validation.jsonl`, `data/test.jsonl`), one row per pulse:

| Column | Meaning |
| --- | --- |
| `culture` | simulated culture, the key into `cultures` |
| `condition`, `trial` | stimulus number within the culture (0 to 15) and repeat of it (0 to 19) |
| `channels` | stimulated electrodes, 1 to 4 of them; electrode `c` is at row `c // 8`, column `c % 8` |
| `amplitude_ua`, `width_us` | pulse amplitude (0.5 to 3 µA) and width (100 to 400 µs) |
| `window_ms` | how long spikes were counted after the pulse (100) |
| `counts` | spikes on each of the 64 electrodes in that window |
| `simulated` | always true |

`cultures` (`data/cultures.jsonl`), one row per culture: `split`, `baseline_hz` (spontaneous rate per electrode,
measured in a separate `baseline_s` = 60 s recording) and `true_rate_hz` (the rate the simulator was given). A real
culture has no `true_rate_hz`: use it to see how far a method is from the truth, not as an input.

```python
from datasets import load_dataset
trials = load_dataset("cellenv/sim-evoked", "trials")            # train, validation, test
cultures = load_dataset("cellenv/sim-evoked", "cultures", split="train")
```

## How it was made

`hf/evoked/generate.py` in the [Cellenv repository](https://github.com/cellenv/cellenv), deterministic for a given
Cellenv version. Each culture gets 16 random stimuli; half of the multi-channel ones are side by side, where
responses overlap. Pulses are 200 ms apart, ten times the simulator's decay time, so one response does not run into the
next. Every run has spike noise of its own and went through the runner and the `stim_response` template's safety envelope.
`stats.json` records the Cellenv version and a SHA-256 for each data file.

## License

CC-BY-4.0. Code that produced it: Apache-2.0 ([NOTICE](https://github.com/cellenv/cellenv/blob/main/NOTICE)). Cite the repository ([CITATION.cff](https://github.com/cellenv/cellenv/blob/main/CITATION.cff)).

To credit the data, copy this line, and add what you changed if you changed anything:

> Data: [cellenv/sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked) by the Cellenv project,
> [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). Simulated data.
