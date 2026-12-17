# mosa-agent-sim

A device agent on Mosa's built-in simulator, for CI, demos and trying the agent protocol without hardware.
It is the generic agent from `packages/mosa-protocol` with the `sim` backend, so there is no code here:

```bash
uv run mosa-server device add sim-02 --kind sim      # prints the agent token once
MOSA_AGENT_TOKEN=... uv run mosa-agent --backend sim --gateway http://127.0.0.1:8700
```
