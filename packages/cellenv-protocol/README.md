# cellenv-protocol

The device agent protocol used by `cellenv-server`: the agent connects out (no inbound ports at the lab), says hello,
sends heartbeats, takes assignments, re-checks them against its own policy and uploads results with the audit head.
The message schemas are in `proto/v1` of the repository.

Part of the [Cellenv](https://github.com/SVAbel/cellenv). Apache-2.0.
