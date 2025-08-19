"""Hospitality inventory: boxes and seats sold against capacity.

Hospitality sells by package and seat; occupancy is judged
per declared unit type with unsold premium inventory valued
at asking price, so discounting decisions see the exact
revenue at risk.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _hosp_bad
from seasonline.money import basis_points_of

__all__ = ("HospitalityBoard", "HospitalityLine", "HospitalityUnit",
           "hospitality_board")


class HospitalityUnit(NamedTuple):
    """One hospitality unit type: capacity, sold, price."""

    hospitality_unit: str
    hospitality_capacity: int
    hospitality_sold: int
    hospitality_price_cents: int


class HospitalityLine(NamedTuple):
    """Occupancy verdict for one unit type."""

    hospitality_line_unit: str
    hospitality_line_occupancy_bp: int
    hospitality_line_unsold_value_cents: int
    hospitality_line_verdict: str


class HospitalityBoard(NamedTuple):
    """All unit types with unsold value total."""

    hospitality_lines: tuple[HospitalityLine, ...]
    hospitality_unsold_value_cents: int
    hospitality_occupancy_bp: int


def hospitality_board(units: Sequence[HospitalityUnit]) -> HospitalityBoard:
    """Occupancy and unsold value per hospitality unit type."""
    refuse_empty(units, "hospitality_no_units",
                 "no hospitality units declared")
    lines: list[HospitalityLine] = []
    unsold_value = capacity_total = sold_total = 0
    for unit in units:
        refuse_negative("hospitality_count_negative",
                        f"unit {unit.hospitality_unit!r}",
                        unit.hospitality_capacity, unit.hospitality_sold,
                        unit.hospitality_price_cents)
        _hosp_bad(unit.hospitality_sold > unit.hospitality_capacity,
                  "hospitality_oversold",
                  f"unit {unit.hospitality_unit!r} sold beyond capacity")
        occupancy_bp = basis_points_of(unit.hospitality_sold,
                                       unit.hospitality_capacity)
        unsold = ((unit.hospitality_capacity - unit.hospitality_sold)
                  * unit.hospitality_price_cents)
        unsold_value += unsold
        capacity_total += unit.hospitality_capacity
        sold_total += unit.hospitality_sold
        verdict = ("sold_out" if unit.hospitality_sold
                   == unit.hospitality_capacity and unit.hospitality_capacity
                   else "soft" if occupancy_bp < 7000 else "healthy")
        lines.append(HospitalityLine(unit.hospitality_unit, occupancy_bp,
                                     unsold, verdict))
    lines.sort(key=lambda line: line.hospitality_line_occupancy_bp)
    return HospitalityBoard(tuple(lines), unsold_value,
                            basis_points_of(sold_total, capacity_total))
