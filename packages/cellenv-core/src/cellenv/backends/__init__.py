"""Backend discovery via the `cellenv.backends` entry-point group, so adapters ship as separate packages."""
from __future__ import annotations

import inspect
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


def open_device(name: str, options: dict | None = None):
    """Open an adapter, with an option it cannot take answered as the typo it is.

    Only the opening is wrapped. A TypeError from further in -- a bug in an adapter, or in us -- has to stay
    a TypeError, because an operator who is told it was their input will look for it in the wrong place.
    """
    backend = load_backend(name)
    try:
        return backend.open(**(options or {}))
    except TypeError as e:
        if "argument" not in str(e):
            raise
        raise ValueError(f"the {name} adapter cannot be opened that way: {e}{_takes(backend)}") from None



def _takes(backend) -> str:
    """The option names an adapter takes: its own open(), or the device class it names in `device_class`."""
    hint = backend.open
    params = inspect.signature(hint).parameters
    if all(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        # An open() that passes everything through says nothing; the device it opens does.
        cls = getattr(backend, "device_class", None)
        if cls is None:
            return ""
        params = inspect.signature(cls).parameters
    names = [n for n, p in params.items()
             if n != "self" and p.kind not in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL)]
    return f"; it takes {', '.join(names)}" if names else ""
