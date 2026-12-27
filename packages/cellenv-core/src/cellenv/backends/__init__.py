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
    """Open an adapter, with an option it cannot take, or cannot take that value, answered as a mistake.

    Only the opening is wrapped, and only the ways an option can be wrong. A bug further in -- a method of
    the adapter's that is called later, or of ours -- stays what it is, because an operator told it was
    their input will look for it in the wrong place.
    """
    return _open_from(load_backend(name), options, name=name)


def _open_from(backend, options: dict | None = None, *, name: str | None = None):
    """The same, for a backend already in hand (the runner holds one). Internal: one public door is enough."""
    name = name or getattr(backend, "name", type(backend).__name__)
    try:
        return backend.open(**(options or {}))
    except TypeError as e:
        if "unexpected keyword argument" in str(e) or "positional argument" in str(e):
            raise ValueError(f"the {name} adapter cannot be opened that way: {e}{_takes(backend)}") from None
        raise ValueError(_opened_with(name, options, e, backend)) from None
    except (ValueError, LookupError, OSError):
        raise                               # already said in the adapter's own words
    except Exception as e:
        # A value an option cannot hold: numpy and friends raise classes of their own for it, and the
        # operator who wrote `-O seed=abc` is owed the options rather than the library's internals.
        raise ValueError(_opened_with(name, options, e, backend)) from None


def _opened_with(name: str, options: dict | None, e: Exception, backend) -> str:
    """Which options were passed, never their values: an adapter's options carry tokens and passwords, and
    this message is printed, written into the result package and sent on to a server with the run's error.
    The exception class is kept, because that is how a bug inside open() stays recognisable as one."""
    asked = ", ".join(options or {}) or "no options"
    return f"the {name} adapter could not be opened with {asked}: {type(e).__name__}: {e}{_takes(backend)}"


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
