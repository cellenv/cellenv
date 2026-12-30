---
title: README
emoji: 🧫
colorFrom: indigo
colorTo: green
sdk: static
pinned: false
---

# Cellenv

Open-source SDK and lab server for experiments on living neural cultures on multi-electrode arrays: write an
experiment once, run it on a simulator or on real hardware, and keep every pulse inside the safety limits in force,
with a hash-chained audit log of what was applied.

The safety envelope is a published format, not only a package: `cellenv-envelope/1` is specified, with a
conformance suite that decides whether an implementation in any language conforms. No vendor's SDK is in the
repository or a dependency of it; each device adapter is its own package.

An experiment can also say which electrodes it wants as a film -- a sheet of holes in micrometres, laid on the array
of the device it runs on -- rather than as channel numbers, so the same plan, and a preregistered study, runs on an
array numbered or spaced differently.

- Code: [github.com/cellenv/cellenv](https://github.com/cellenv/cellenv) (Apache-2.0)
- Install: `pip install cellenv`, or `pip install cellenv-server` for the lab server and its console.
- Try the safety envelope in your browser: [envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground)
- Simulator runs of the built-in templates: [sim-runs](https://huggingface.co/datasets/cellenv/sim-runs)
- Evoked responses to train a model on: [sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked), and the model to
  beat: [sim-evoked-baseline](https://huggingface.co/cellenv/sim-evoked-baseline)
- The envelope's conformance suite: [envelope-conformance](https://huggingface.co/datasets/cellenv/envelope-conformance)
- Test cases for a device agent that checks signed orders, in any language:
  [gateway-signing-conformance](https://huggingface.co/datasets/cellenv/gateway-signing-conformance)

The runs, the responses and the model come from the built-in simulator. None of it is data from living cells.
Cellenv is a research and software project, validated on its simulator only. Compatibility with physical hardware and biological safety are not established, and it is not for clinical use: [DISCLAIMER.md](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.md).
