"""Backend discovery via the `mosa.backends` entry-point group, so adapters ship as separate packages."""
from __future__ import annotations
from importlib.metadata import entry_points

from ..device import Backend


def load_backend(name: str, **kwargs) -> Backend:
    if name == "sim":
        from .sim import SimBackend
        return SimBackend(**kwargs)
    for ep in entry_points(group="mosa.backends"):
        if ep.name == name:
            return ep.load()(**kwargs)
    raise LookupError(f"no mosa backend named {name!r}; install its adapter package (e.g. mosa-backend-{name})")
