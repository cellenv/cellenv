# A lab on your machine

Three commands bring up the whole system — a gateway, a device agent against the simulator, and a run that
goes the whole way through — and then check that what it produced holds together.

```bash
make lab-up      # gateway on http://127.0.0.1:8700, agent connected, device registered with a culture
make lab-check   # submit a real job and take the result apart
make lab-down    # stop it, keeping the data (CLEAN=1 deletes the volumes too)
```

`make lab-up` builds the image, waits until the gateway is healthy, registers a device with a culture, and
starts an agent against the built-in simulator. It takes a few minutes the first time and seconds after
that.

## Why a stack and not just the server

`deploy/compose/compose.yaml` runs the gateway on its own, the way a lab deploys it. That is enough to open
the console, and not enough to run anything: a job is queued by the gateway, assigned to a device agent,
carried out there against the hardware, and uploaded back as a result package. Without an agent, a job
waits forever.

`deploy/compose/compose.lab.yaml` adds that agent, and the registration a device needs before it can be
sent work. The point is to make the whole path real on one machine, so a template, a policy change or a
protocol change can be tried end to end rather than in a unit test.

The gateway binds to `127.0.0.1` and seeds the API token `dev-token`. Device tokens live in a volume the
containers share. That is fine here and nowhere else — it is not a deployment, and
[the operations page](ops/operations.md) is the one to follow for a real lab.

## What `make lab-check` proves

A stack that starts is not a stack that works. `scripts/stack_check.py` submits a `stim_response` run to the
running gateway, waits for the agent to carry it out, and then checks every claim the result makes:

| Check | Why it is here |
|---|---|
| The gateway is ready and serves its environment | The database, data folder and lab policy are in place |
| A device agent is online, and reports its software | Proves the two halves are actually talking |
| The job went to the device it asked for | The request field is `device`; a wrong name is accepted and silently gives you the built-in simulator |
| The job completed | A real run, with stimulation, not a dry run |
| The manifest validates against `proto/v1/result.schema.json` | Against the published contract, not a shape the script believes in |
| Every file is present, the size and the digest the manifest claims | A manifest that lists files it does not have is worse than no manifest |
| The audit chain verifies, and its head is the recorded one | The run's record has not been edited, and it is the record the manifest points at |
| The recorded policy is the one its digest names | Checkable from the package alone, because the package carries the policy |
| What applied is at least as strict as the lab policy | The gateway stacks a policy and the agent intersects it again with the device's own limits, so the digests differ by design. The direction is what matters |
| The run actually stimulated | Charge delivered, so the guard was asked real questions |
| The run ran under the software the agent reports | The environment digest recorded with the run is the one the device says it is running |

Every one of those is checked against something the stack itself says rather than a constant in the script,
and every one has been wrong at some point in a system like this. Two of them were wrong in this repository
while the script was being written: an agent configured with a `ws://` address connected, accepted a job,
stimulated a culture and only then found it could not upload the result, and a device registered without a
culture could not be sent work with no hint of which command fixes it.

## Notebooks

```bash
make lab-notebook   # JupyterLab on http://127.0.0.1:8888, against the running gateway
```

The notebooks in `research/` run against the gateway rather than a local simulator, so what they show is
what the lab server would show. `CELLENV_URL` and `CELLENV_TOKEN` are already set inside the container.

## Logs and poking around

```bash
make lab-logs                                            # follow everything
docker compose -f deploy/compose/compose.lab.yaml logs agent
curl -H "Authorization: Bearer dev-token" http://127.0.0.1:8700/api/v1/environment | jq
cellenv login http://127.0.0.1:8700 --token dev-token     # then cellenv jobs, cellenv job <id>
```

## What this is not

It is one gateway, one simulated device and a fixed token on a loopback address. It says nothing about how
the system behaves with real hardware, a real network, or more than one agent, and the simulator is a
generator of plausible-looking spikes rather than a model of a culture. What it does say is that the
contracts hold and the path is wired together, which is what you want to know before changing any of it.
