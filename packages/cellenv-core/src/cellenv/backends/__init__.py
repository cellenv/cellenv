"""Backend discovery via the `cellenv.backends` entry-point group, so adapters ship as separate packages."""
from __future__ import annotations

from importlib.metadata import entry_points

from ..device import Backend


def load_backend(name: str, **kwargs) -> Backend:
    if name == "sim":
        from .sim import SimBackend
        return SimBackend(**kwargs)
    if name == "replay":
        from .replay import ReplayBackend
        return ReplayBackend(**kwargs)
    for ep in entry_points(group="cellenv.backends"):
        if ep.name == name:
            return ep.load()(**kwargs)
    raise LookupError(f"no cellenv backend named {name!r}; install its adapter package (e.g. cellenv-backend-{name})")
