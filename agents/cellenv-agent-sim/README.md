# cellenv-agent-sim

A device agent on Cellenv's built-in simulator, for CI, demos and trying the agent protocol without hardware.
It is the generic agent from `packages/cellenv-protocol` with the `sim` backend, so there is no code here:

```bash
uv run cellenv-server device add sim-02 --kind sim      # prints the agent token once
CELLENV_AGENT_TOKEN=... uv run cellenv-agent --backend sim --gateway http://127.0.0.1:8700
```
