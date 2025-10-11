"""Commercial yield per declared asset class.

Yield is revenue per available unit (seat, board metre,
post); classes are compared on declared units so a large
low-yield inventory cannot hide behind gross revenue.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("YieldBoard", "YieldClass", "YieldLine", "yield_board")


class YieldClass(NamedTuple):
    """Declared revenue and units for one asset class."""

    yield_asset_class: str
    yield_revenue_cents: int
    yield_units_available: int
    yield_units_sold: int


class YieldLine(NamedTuple):
    """Per-unit yield verdict for one asset class."""

    yield_line_class: str
    yield_line_per_sold_cents: int
    yield_line_per_available_cents: int
    yield_line_verdict: str


class YieldBoard(NamedTuple):
    """All classes ranked by per-available yield."""

    yield_lines: tuple[YieldLine, ...]
    yield_best_class: str


def yield_board(classes: Sequence[YieldClass]) -> YieldBoard:
    """Revenue per sold and per available unit, by class."""
    refuse_empty(classes, "yield_no_classes",
                 "no commercial asset classes declared")
    lines: list[YieldLine] = []
    for asset in classes:
        refuse_negative("yield_count_negative",
                        f"class {asset.yield_asset_class!r}",
                        asset.yield_revenue_cents,
                        asset.yield_units_available,
                        asset.yield_units_sold)
        per_sold = (asset.yield_revenue_cents // asset.yield_units_sold
                    if asset.yield_units_sold else 0)
        per_available = (asset.yield_revenue_cents
                         // asset.yield_units_available
                         if asset.yield_units_available else 0)
        verdict = ("unsold" if not asset.yield_units_sold
                   else "selling")
        lines.append(YieldLine(asset.yield_asset_class, per_sold,
                               per_available, verdict))
    lines.sort(key=lambda line: -line.yield_line_per_available_cents)
    return YieldBoard(tuple(lines), lines[0].yield_line_class)
