# mosa-core

Vendor-neutral experiment templates, runner and CLI for cultured-neuron hardware. Write an experiment once and run it
on the built-in simulator or on any device that has a Mosa backend.

```bash
pip install mosa-core
mosa templates
mosa run stim_response --backend sim --param channels=[1,2,3]
```

Part of the [Mosa SDK](https://github.com/SVAbel/mosa-sdk). Apache-2.0.
