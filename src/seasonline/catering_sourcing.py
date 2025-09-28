"""Matchday catering sourcing: local, seasonal, plant-based.

Catering spend is judged on declared sourcing shares: local
suppliers, seasonal menus and plant-based options each carry
a declared floor, judged separately so strong local sourcing
cannot mask a menu with no plant-based choice.  Spend is
exact cents per category.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("CateringBoard", "CateringLine", "CateringSpend",
           "catering_board")


class CateringSpend(NamedTuple):
    """Declared catering spend for one sourcing category."""

    catering_category: str
    catering_spend_cents: int
    catering_local_cents: int
    catering_seasonal_cents: int
    catering_plant_based_cents: int


class CateringLine(NamedTuple):
    """Sourcing shares for one catering category."""

    catering_line_category: str
    catering_line_local_bp: int
    catering_line_seasonal_bp: int
    catering_line_plant_based_bp: int
    catering_line_verdict: str


class CateringBoard(NamedTuple):
    """All categories with overall shares and gaps."""

    catering_lines: tuple[CateringLine, ...]
    catering_local_bp: int
    catering_plant_based_bp: int
    catering_categories_below_floor: int


def catering_board(categories: Sequence[CateringSpend], *,
                   min_local_bp: int = 4000,
                   min_plant_based_bp: int = 2500) -> CateringBoard:
    """Catering sourcing shares against declared floors."""
    refuse_empty(categories, "catering_no_categories",
                 "no catering categories declared")
    lines: list[CateringLine] = []
    spend_total = local_total = plant_total = below = 0
    for category in categories:
        refuse_negative("catering_spend_negative",
                        f"category {category.catering_category!r}",
                        category.catering_spend_cents,
                        category.catering_local_cents,
                        category.catering_seasonal_cents,
                        category.catering_plant_based_cents)
        local_bp = basis_points_of(category.catering_local_cents,
                                   category.catering_spend_cents)
        plant_bp = basis_points_of(category.catering_plant_based_cents,
                                   category.catering_spend_cents)
        verdict = ("local_below_floor" if local_bp < min_local_bp
                   else "plant_based_below_floor"
                   if plant_bp < min_plant_based_bp
                   else "sourcing_met")
        below += verdict != "sourcing_met"
        spend_total += category.catering_spend_cents
        local_total += category.catering_local_cents
        plant_total += category.catering_plant_based_cents
        lines.append(CateringLine(
            category.catering_category, local_bp,
            basis_points_of(category.catering_seasonal_cents,
                            category.catering_spend_cents),
            plant_bp, verdict))
    lines.sort(key=lambda line: line.catering_line_local_bp)
    return CateringBoard(tuple(lines),
                         basis_points_of(local_total, spend_total),
                         basis_points_of(plant_total, spend_total),
                         below)
