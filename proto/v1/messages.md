# Cellenv agent protocol v1 (`cellenv-agent/1`)

Between a gateway (the lab server `cellenv-server`, or the hosted gateway) and a device agent
(`cellenv-agent`, `cellenv-agent-cl`, …). Implemented in `packages/cellenv-protocol`; required fields per
message are generated into `messages.schema.json`.

## Transport

* The **agent opens** one WebSocket to `{gateway}/agent/v1/connect` with `Authorization: Bearer <device token>`.
  Labs open no inbound port. A second connection from the same device replaces the first.
* Every frame is a JSON object with a `type`.
* Result files go over HTTPS, not the socket: `PUT {gateway}/agent/v1/runs/{run_id}/bundle` (tar.gz), same token.

## Messages

| type | from | fields | meaning |
|---|---|---|---|
| `hello` | agent | protocol, agent_version, backend, device_kind, channel_count, limits, templates, running, audit_key_id | first frame; `audit_key_id` names the key the agent signs its audit logs with, or is null; `limits` is the device's own policy (`envelope.schema.json`), `templates` maps id → version the agent can run |
| `welcome` | gateway | device_id, heartbeat_s | accepted |
| `heartbeat` | agent | run_id, state, outbox | every `heartbeat_s` (5 s) |
| `assign` | gateway | run_id, job_id, template, version, params, culture_id, health, policy, lease_until | run this; `policy` is lab ∩ project as approved when the job was submitted. Optional `culture`: species, cell_line and cell_type, each `{name, id}`, recorded in the result and used for nothing else |
| `ack` | agent | run_id | the agent's own check passed and the run started |
| `reject` | agent | run_id, code, reason | the agent's own check refused it (`SPEC_INVALID`, `SAFETY_ENVELOPE`, `TEMPLATE_MISMATCH`, `BUSY`, `SIGNATURE_INVALID`) |
| `progress` | agent | run_id, event | every template event (`progress`, `trial`, …) |
| `cancel` | gateway | run_id, reason | stop at the next stimulation boundary |
| `artifact_ready` | agent | run_id, bytes, sha256 | a result bundle is ready |
| `upload` | gateway | run_id, url | where to PUT it |
| `complete` | agent | run_id, state, error, summary, manifest | after the upload; `manifest` is `result.schema.json` |
| `received` | gateway | run_id | stored and verified; the agent deletes its copy |
| `error` | gateway | message | the last frame was not understood |

## Rules

1. **The agent's check is final.** It intersects its device limits with `policy`, re-checks the job before `ack`,
   and the Guard checks every pulse during the run. The gateway's preflight is the first of two checks, not the only one.
2. **A run never depends on the connection.** If the socket drops mid-run the run finishes; the bundle and
   `complete` wait in the agent's outbox and are sent after reconnecting. The gateway ignores duplicates by `run_id`.
   Nor does it depend on the agent staying up: a run cut off by a crash is closed at the next start from what it
   had written, and sent as `FAILED` with `INTERRUPTED`.
3. **The lease is enforced by the agent.** Past `lease_until` it stops stimulating by itself (`LEASE_EXPIRED`).
4. **No silent retries.** A run that started and failed is not re-run on the same culture automatically. An `assign`
   for a `run_id` the agent is running is answered with `ack`, and for one it has finished with `artifact_ready`.
5. **Signed orders, where a gateway key is set.** With a gateway key on both sides, every `assign`, `cancel` and
   `upload` carries `issued_at`, `key_id` and `sig`: an HMAC-SHA256 over the canonical JSON of the message without
   `sig`. An agent holding a key runs nothing that is unsigned, signed with another key, or dated more than 300 s
   from its own clock in either direction, and answers an assignment it cannot check with
   `reject SIGNATURE_INVALID`. A `sig`, `key_id` or `issued_at` that is not text or not a number is refused the
   same way: everything in a frame is checked before it is used. An agent holding no key accepts
   messages as before, so the two sides can be given the key one at a time. `hello` says `requires_signed` and
   `gateway_key_ids`; `welcome` says `gateway_key_id`. The key itself never goes over the wire.

   The canonical JSON is the message as sent, with these things settled:
   - Object keys are sorted by Unicode code point at every level. Lists keep their order. There is no whitespace
     between tokens.
   - In strings, `"` and `\` are escaped, control characters are `\b`, `\t`, `\n`, `\f`, `\r` or `\u00xx`, and
     everything from U+007F up is `\uxxxx` in lowercase, as a surrogate pair above U+FFFF. `/` is not escaped.
   - A number keeps the text it was sent with: `1.0` stays `1.0`, `1e-05` stays `1e-05`. A receiver in a language
     that reads `1.0` as `1` has to keep that text, not write the number again. A gateway writes a number the way
     Python's `json` does.

   `packages/cellenv-protocol/src/cellenv_protocol/conformance/` holds cases that check all of this in any language.
6. **Gateway timeouts** (lab server defaults): no heartbeat for 60 s → device `unreachable`, no new assignments,
   an assigned-but-unstarted job goes back to the queue; no word for 30 min → a running job is `FAILED AGENT_LOST`.

## Versioning

A breaking change is `cellenv-agent/2` in `proto/v2/`. Agents announce their version in `hello`; a gateway
refuses versions it does not speak with an `error` and closes the socket.
