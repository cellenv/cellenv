# mosa-protocol

The device agent protocol used by `mosa-server`: the agent connects out (no inbound ports at the lab), says hello,
sends heartbeats, takes assignments, re-checks them against its own policy and uploads results with the audit head.
The message schemas are in `proto/v1` of the repository.

Part of the [Mosa SDK](https://github.com/SVAbel/mosa-sdk). Apache-2.0.
