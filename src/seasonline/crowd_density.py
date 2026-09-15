"""Crowd density per stand against declared safe density.

Density is crowd over usable area, judged per stand at a
declared persons-per-square-metre cap stated in basis points
so fractional caps stay exact integers.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _density_bad

__all__ = ("CrowddensityBoard", "CrowddensityLine", "CrowddensityStand", "crowddensity_board")


class CrowddensityStand(NamedTuple):
    """One stand's crowd and usable area in square metres."""

    crowddensity_stand: str
    crowddensity_crowd: int
    crowddensity_area_m2: int


class CrowddensityLine(NamedTuple):
    """Density verdict for one stand."""

    crowddensity_line_stand: str
    crowddensity_line_per_m2_bp: int
    crowddensity_line_excess_people: int
    crowddensity_line_verdict: str


class CrowddensityBoard(NamedTuple):
    """All stands with the count over safe density."""

    crowddensity_lines: tuple[CrowddensityLine, ...]
    crowddensity_over_cap: int
    crowddensity_binding_stand: str


def crowddensity_board(stands: Sequence[CrowddensityStand], *,
                  cap_per_m2_bp: int = 20000) -> CrowddensityBoard:
    """Persons-per-square-metre density against the cap."""
    refuse_empty(stands, "crowddensity_no_stands", "no stands declared")
    _density_bad(cap_per_m2_bp <= 0, "crowddensity_cap_not_positive",
                 "density cap must be positive")
    lines: list[CrowddensityLine] = []
    over = 0
    for stand in stands:
        refuse_negative("crowddensity_count_negative",
                        f"stand {stand.crowddensity_stand!r}", stand.crowddensity_crowd)
        _density_bad(stand.crowddensity_area_m2 <= 0, "crowddensity_area_not_positive",
                     f"stand {stand.crowddensity_stand!r} area must be positive")
        per_m2_bp = stand.crowddensity_crowd * 10000 // stand.crowddensity_area_m2
        capacity = cap_per_m2_bp * stand.crowddensity_area_m2 // 10000
        excess = max(0, stand.crowddensity_crowd - capacity)
        verdict = ("over_cap" if excess
                   else "at_cap" if per_m2_bp >= cap_per_m2_bp * 9 // 10
                   else "within_cap")
        over += verdict == "over_cap"
        lines.append(CrowddensityLine(stand.crowddensity_stand, per_m2_bp, excess,
                                 verdict))
    lines.sort(key=lambda line: -line.crowddensity_line_per_m2_bp)
    return CrowddensityBoard(tuple(lines), over, lines[0].crowddensity_line_stand)
