"""Template catalog: the built-in v1 templates plus any installed or loaded from a file.

Third-party packages add templates through the `cellenv.templates` entry-point group:

    [project.entry-points."cellenv.templates"]
    my_protocol = "my_pkg.templates:MyProtocol"

A single file works too: `cellenv run my_protocol --template-file my_protocol.py`, or `load_template_file()`.
"""
from __future__ import annotations

import difflib
import importlib.util
import inspect
import sys
import warnings
from importlib.metadata import entry_points
from pathlib import Path

from ..template import Template
from .activity_clamp import ActivityClamp
from .baseline import Baseline
from .reservoir_features import ReservoirFeatures
from .stim_response import StimResponse
from .validation import Validation

BUILTIN = (Baseline, StimResponse, ReservoirFeatures, ActivityClamp, Validation)   # open-loop, one closed loop, one check

# id -> Template class. Kept as a plain dict: the server, the agent runtime and the CLI all read it.
REGISTRY: dict[str, type[Template]] = {t.id: t for t in BUILTIN}


class TemplateNotFound(LookupError):
    def __init__(self, name: str):
        self.name = name
        close = difflib.get_close_matches(name, list(REGISTRY), n=3)
        hint = f" Did you mean {', '.join(close)}?" if close else ""
        super().__init__(f"no template named {name!r}.{hint} Installed: {', '.join(sorted(REGISTRY))}")


def register(template: type[Template], *, replace: bool = False) -> type[Template]:
    """Add a template to the catalog. Usable as a class decorator."""
    if not (inspect.isclass(template) and issubclass(template, Template)) or not getattr(template, "id", None):
        raise TypeError(f"{template!r} is not a Template subclass with an `id`")
    existing = REGISTRY.get(template.id)
    if existing is not None and existing is not template and not replace:
        raise ValueError(f"template id {template.id!r} is already registered by {existing.__module__}")
    REGISTRY[template.id] = template
    return template


def get(name: str) -> type[Template]:
    """Look up a template by `id` or `id@version` (the version must match when given)."""
    tid, _, version = name.partition("@")
    tpl = REGISTRY.get(tid)
    if tpl is None:
        raise TemplateNotFound(tid)
    if version and version != tpl.version:
        raise LookupError(f"template {tid!r} is installed at version {tpl.version}, not {version}")
    return tpl


def load_template_file(path: str | Path) -> list[type[Template]]:
    """Import a Python file and register every Template subclass defined in it."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"template file not found: {path}")
    name = f"cellenv_user_templates.{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    # Compiled from the source each time. A cached .pyc is matched by size and whole seconds, so a file edited
    # within a second of its last import could run as it was before the edit.
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    found = [obj for obj in vars(module).values()
             if inspect.isclass(obj) and issubclass(obj, Template) and obj is not Template
             and obj.__module__ == name and getattr(obj, "id", None)]
    if not found:
        raise ValueError(f"{path} defines no Template subclass with an `id`")
    for t in found:
        register(t, replace=True)
    return found


def _load_entry_points() -> None:
    for ep in entry_points(group="cellenv.templates"):
        try:
            register(ep.load())
        except Exception as e:   # a broken plugin must not take the built-in catalog down with it
            warnings.warn(f"cellenv: skipped template plugin {ep.name!r} ({ep.value}): {e}", stacklevel=2)


_load_entry_points()

__all__ = ["BUILTIN", "REGISTRY", "Baseline", "ReservoirFeatures", "StimResponse", "TemplateNotFound", "Validation",
           "get", "load_template_file", "register"]
