"""Lazy re-exports for split engine modules.

When a module splits at a seam, the new half imports the old half
for shared types while old callers still import the moved names
from the old half.  An eager re-export is circular whichever half
loads first, so the old half resolves moved names through this
helper from its module ``__getattr__`` -- one spelling of that
dance instead of a copy per split.
"""

import importlib
from collections.abc import Callable, Collection


def lazy_reexport(module_name: str, names: Collection[str], attr: str,
                  owner: str) -> object:
    """Resolve ``attr`` from ``module_name`` if it is a moved name."""
    if attr in names:
        return getattr(importlib.import_module(module_name), attr)
    raise AttributeError(f"module {owner!r} has no attribute {attr!r}")


def make_lazy_getattr(module_name: str, names: Collection[str],
                      owner: str) -> Callable[[str], object]:
    """Module ``__getattr__`` resolving moved names from ``module_name``."""
    def _lazy_getattr(attr: str) -> object:
        return lazy_reexport(module_name, names, attr, owner)

    return _lazy_getattr
