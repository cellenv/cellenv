"""Replace each NotImplementedError with calls into the vendor API."""
from cellenv import SpikeWindow
from cellenv.envelope import Pulse


class ExampleDevice:
    channel_count = 64
    is_simulated = False

    def __init__(self, **options):
        self.options = options

    def now(self) -> float:
        raise NotImplementedError("seconds since this session started")

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        raise NotImplementedError("deliver one charge-balanced biphasic pulse; return the delivery time")

    def observe(self, duration_s: float) -> SpikeWindow:
        raise NotImplementedError("block for duration_s; return per-channel counts and (t, channel) events")

    def start_recording(self, path: str) -> None:
        raise NotImplementedError

    def stop_recording(self) -> str | None:
        raise NotImplementedError

    def info(self) -> dict:
        return {"backend": "example", "options": self.options}

    def close(self) -> None:
        pass


class ExampleBackend:
    name = "example"

    def open(self, **options) -> ExampleDevice:
        return ExampleDevice(**options)
