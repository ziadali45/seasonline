"""Single-use plastics phase-out by declared item.

Each single-use item declares units per matchday and whether
a reusable alternative is in place; items without an
alternative are named with season units at the declared
matchday count, so phase-out priority is by volume.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("PlasticsBoard", "PlasticsItem", "PlasticsLine",
           "plastics_board")


class PlasticsItem(NamedTuple):
    """One declared single-use item and its alternative."""

    plastic_item: str
    plastic_units_per_matchday: int
    plastic_alternative_in_place: bool


class PlasticsLine(NamedTuple):
    """Phase-out verdict for one item."""

    plastic_line_item: str
    plastic_line_season_units: int
    plastic_line_verdict: str


class PlasticsBoard(NamedTuple):
    """All items with unaddressed season units."""

    plastic_lines: tuple[PlasticsLine, ...]
    plastic_unaddressed_units: int
    plastic_items_open: int


def plastics_board(items: Sequence[PlasticsItem], *,
                   matchdays: int) -> PlasticsBoard:
    """Single-use items judged on alternative coverage."""
    refuse_empty(items, "plastic_no_items",
                 "no single-use items declared")
    refuse_negative("plastic_matchdays_negative", "matchdays", matchdays)
    lines: list[PlasticsLine] = []
    unaddressed = open_items = 0
    for item in items:
        refuse_negative("plastic_count_negative",
                        f"item {item.plastic_item!r}",
                        item.plastic_units_per_matchday)
        season_units = item.plastic_units_per_matchday * matchdays
        verdict = ("alternative_in_place"
                   if item.plastic_alternative_in_place
                   else "no_alternative")
        if verdict == "no_alternative":
            open_items += 1
            unaddressed += season_units
        lines.append(PlasticsLine(item.plastic_item, season_units,
                                  verdict))
    lines.sort(key=lambda line: -line.plastic_line_season_units)
    return PlasticsBoard(tuple(lines), unaddressed, open_items)
