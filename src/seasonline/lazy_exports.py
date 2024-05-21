"""Lazy re-exports for split engine modules.

When a module splits at a seam, the new half imports the old half
for shared types while old callers still import the moved names
from the old half.  An eager re-export is circular whichever half
loads first, so the old half resolves moved names through this
helper from its module ``__getattr__`` -- one spelling of that
dance instead of a copy per split.
"""

import importlib


def lazy_reexport(module_name: str, names: frozenset[str], attr: str,
                  owner: str) -> object:
    """Resolve ``attr`` from ``module_name`` if it is a moved name."""
    if attr in names:
        return getattr(importlib.import_module(module_name), attr)
    raise AttributeError(f"module {owner!r} has no attribute {attr!r}")
