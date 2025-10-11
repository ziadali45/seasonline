"""Crowd density per stand against declared safe density.

Density is crowd over usable area, judged per stand at a
declared persons-per-square-metre cap stated in basis points
so fractional caps stay exact integers.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _density_bad

__all__ = ("DensityBoard", "DensityLine", "DensityStand", "density_board")


class DensityStand(NamedTuple):
    """One stand's crowd and usable area in square metres."""

    density_stand: str
    density_crowd: int
    density_area_m2: int


class DensityLine(NamedTuple):
    """Density verdict for one stand."""

    density_line_stand: str
    density_line_per_m2_bp: int
    density_line_excess_people: int
    density_line_verdict: str


class DensityBoard(NamedTuple):
    """All stands with the count over safe density."""

    density_lines: tuple[DensityLine, ...]
    density_over_cap: int
    density_binding_stand: str


def density_board(stands: Sequence[DensityStand], *,
                  cap_per_m2_bp: int = 20000) -> DensityBoard:
    """Persons-per-square-metre density against the cap."""
    refuse_empty(stands, "density_no_stands", "no stands declared")
    _density_bad(cap_per_m2_bp <= 0, "density_cap_not_positive",
                 "density cap must be positive")
    lines: list[DensityLine] = []
    over = 0
    for stand in stands:
        refuse_negative("density_count_negative",
                        f"stand {stand.density_stand!r}", stand.density_crowd)
        _density_bad(stand.density_area_m2 <= 0, "density_area_not_positive",
                     f"stand {stand.density_stand!r} area must be positive")
        per_m2_bp = stand.density_crowd * 10000 // stand.density_area_m2
        capacity = cap_per_m2_bp * stand.density_area_m2 // 10000
        excess = max(0, stand.density_crowd - capacity)
        verdict = ("over_cap" if excess
                   else "at_cap" if per_m2_bp >= cap_per_m2_bp * 9 // 10
                   else "within_cap")
        over += verdict == "over_cap"
        lines.append(DensityLine(stand.density_stand, per_m2_bp, excess,
                                 verdict))
    lines.sort(key=lambda line: -line.density_line_per_m2_bp)
    return DensityBoard(tuple(lines), over, lines[0].density_line_stand)
