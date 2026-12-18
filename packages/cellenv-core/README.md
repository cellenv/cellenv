# cellenv

Vendor-neutral experiment templates, runner and CLI for cultured-neuron hardware. Write an experiment once and run it
on the built-in simulator or on any device that has a Cellenv backend.

```bash
pip install cellenv
cellenv templates
cellenv run stim_response --backend sim --param channels=[1,2,3]
```

Part of the [Cellenv](https://github.com/SVAbel/cellenv). Apache-2.0.
