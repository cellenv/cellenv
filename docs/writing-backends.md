# Writing backends

A backend connects Cellenv to a device: a vendor's hardware, a different simulator, or a replay of recorded
data.

```bash
cellenv init backend my-device
cd my-device && pip install -e .
cellenv doctor                      # my_device is listed under backends
```

It writes the package, the `cellenv.backends` entry point, an agent script, a `Device` with one `TODO` per
call, and a test that runs the built-in templates on your device once those calls work.
That skeleton is the only adapter form this project ships. No vendor adapter lives here: putting one in
this repository would pull the vendor's SDK terms onto a tree that is otherwise Apache-2.0 and readable by
anyone, so each adapter is its own package under whatever terms its vendor requires.

## The interface

```python
class Backend(Protocol):
    name: str
    def open(self, **options) -> Device: ...

class Device(Protocol):
    channel_count: int
    is_simulated: bool
    def now(self) -> float: ...                                       # seconds since open
    def stim(self, channels: list[int], pulse: Pulse) -> float: ...   # deliver one pulse, return its time
    def observe(self, duration_s: float) -> SpikeWindow: ...          # block, return spikes in the window
    def start_recording(self, path: str) -> None: ...
    def stop_recording(self) -> str | None: ...
    def info(self) -> dict: ...                                       # model, firmware, serial: goes in manifests
    def close(self) -> None: ...
```

What `stim` returns is recorded as the delivery time and used by the rate limit, so return the device's own time
for the pulse, not the time of the call. If the device did not take the pulse, raise. `channel_count` must be what
this device has: a pulse on any other channel is denied. `now` must always be a finite number.

Keep the vendor's timestamps, frames and units inside the device. Cellenv sees seconds, channel indices
0 to `channel_count - 1`, µs and µA. `is_simulated` must be true for anything that is not a living culture;
results and the console label simulated runs.

## Register it

```toml
[project.entry-points."cellenv.backends"]
myvendor = "cellenv_backend_myvendor:MyVendorBackend"
```

Then `cellenv run stim_response --backend myvendor ...` works locally, and `cellenv-agent --backend myvendor`
connects the device to a lab server.

## Device limits

Add the hardware's own hard limits as a device policy (see `cellenv_protocol/limits.py`) or ship a policy file
and pass `--policy` to the agent. The agent intersects them with whatever the server sends, so a server can
never ask for more than the device allows.

## Test it

Run the built-in templates through the backend, as the generated `tests/test_backend.py` does, and check
that `stim` is never called for a pulse the guard denies. The vendor SDK stays inside your package: `make
license` fails if an import of one appears anywhere in this repository. Do not copy vendor code or vendor
documentation into either tree, and do not hard-code a vendor's published limits as a device's limits: a lab
declares those on the device record, because a number copied from a datasheet goes stale and then reads as a
safety claim that is wrong.
