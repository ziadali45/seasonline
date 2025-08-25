"""Training compensation owed when academy players move.

Compensation is declared per training year by category; a
move prices each year at its category rate exactly, with
years before the declared start age excluded by rule, never
by rounding.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _comp_bad

__all__ = ("CompensationBoard", "TrainingYear", "compensation_board")


class TrainingYear(NamedTuple):
    """One declared training year and its category."""

    comp_age: int
    comp_category: str


class CompensationBoard(NamedTuple):
    """Compensation owed for one player's move."""

    comp_years_counted: int
    comp_years_excluded: int
    comp_total_cents: int
    comp_by_category: tuple[tuple[str, int], ...]


def compensation_board(years: Sequence[TrainingYear], *,
                       rates_cents: dict[str, int],
                       start_age: int = 12) -> CompensationBoard:
    """Price declared training years at category rates."""
    refuse_empty(years, "compensation_no_years",
                 "no training years declared")
    refuse_empty(rates_cents, "compensation_no_rates",
                 "no category rates declared")
    by_category: dict[str, int] = {}
    counted = excluded = total = 0
    for year in years:
        _comp_bad(year.comp_category not in rates_cents,
                  "compensation_category_unknown",
                  f"category {year.comp_category!r} has no declared rate")
        refuse_negative("compensation_age_negative", "training year",
                        year.comp_age)
        if year.comp_age < start_age:
            excluded += 1
            continue
        rate = rates_cents[year.comp_category]
        by_category[year.comp_category] = (
            by_category.get(year.comp_category, 0) + rate)
        counted += 1
        total += rate
    return CompensationBoard(counted, excluded, total,
                             tuple(sorted(by_category.items())))
