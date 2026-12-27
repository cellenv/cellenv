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

## Say what the device is

`spec()` is optional, and the one call a lab checks the wiring with. Answer it from the hardware, not from a
datasheet:

```python
from cellenv.device import DeviceSpec, grid_electrodes

def spec(self) -> DeviceSpec:
    return DeviceSpec(backend="myvendor", model=self._model, channel_count=self.channel_count,
                      is_simulated=False,
                      electrodes=grid_electrodes(8, 8, 200.0, skip=(0, 7, 56, 63)),  # or the device's own map
                      calls=["stim", "observe", "record", "close"],
                      round_trip_ms=None,        # leave to the measurement unless the device states it
                      settle_ms=100.0,           # the blanking or recovery window, if the hardware has one
                      notes=["channels are the vendor's numbering, corners unwired"])
```

`electrodes` carries each channel's position in micrometres from the array's origin, so a channel map off by
a row comes out of `cellenv backend check` instead of out of a result that will not repeat. `calls` is what
the adapter really implements, not what the protocol lists. Leave a timing at `None` rather than guessing: a
number that came from a datasheet and not from the device is worse than no number, because the check then
compares the lab's belief with the vendor's brochure. An adapter without `spec()` keeps working, and the
check says the layout is unknown rather than inventing one.

`cellenv.layout` has the array shapes in common use, and a `Layout` carries its sites and their coupling, so
an adapter whose device is one of those shapes can answer `electrodes=list(layout.get("mea-60").electrodes)`
instead of writing the map out. A layout's channels are numbered 0 upwards, as a `Device`'s channels are; if
the vendor's own numbering skips, map it in the adapter and say so in `notes`.

## Register it

```toml
[project.entry-points."cellenv.backends"]
myvendor = "cellenv_backend_myvendor:MyVendorBackend"
```

Then `cellenv run stim_response --backend myvendor ...` works locally, and `cellenv-agent --backend myvendor`
connects the device to a lab server.

An adapter that records what it sees gets a second use for free: `cellenv run --backend replay -O path=...`
reads a recording back as a device, so an analysis over that session can be run again without the rig. What
a recording needs for that is spike times and channels under the names `spike_t` and `spike_ch` in an `.npz`,
and, if it has one, the device spec as JSON under `device_spec`, which is what tells the replay the array and
whether the data was simulated. Write `recorded_span` as `[from, to]` on the device's clock too: without it a
replay has to take the last spike as the end, which cuts off recorded silence, and a run asked for longer than
the recording covers fails rather than answering with silence that was never recorded.

Set `device_class` on the backend to the device class it opens, and an option nobody's adapter takes comes
back naming the ones yours does instead of as a `TypeError`. Cellenv never puts an option's value in a
message, because a failed open is printed, written into the result package and sent on to a server with the
run's error -- so keep tokens, passwords and keys out of the messages your own adapter raises, and name the
option instead.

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
