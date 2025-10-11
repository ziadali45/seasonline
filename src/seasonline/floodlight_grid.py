"""Floodlight uniformity from a declared lux grid.

Average lux flatters a pitch with dark corners; uniformity is
minimum over average, judged with the darkest reading named.
Readings are declared grid facts in lux, never estimated from
lamp counts.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _lux_bad
from seasonline.money import basis_points_of

__all__ = ("LuxBoard", "lux_board")


class LuxBoard(NamedTuple):
    """Uniformity verdict for one declared lux grid."""

    lux_readings: int
    lux_minimum: int
    lux_maximum: int
    lux_average_bp: int
    lux_uniformity_bp: int
    lux_below_minimum: int
    lux_verdict: str


def lux_board(readings: Sequence[int], *, min_average_lux: int,
              min_uniformity_bp: int = 6000,
              min_single_lux: int = 0) -> LuxBoard:
    """Average, uniformity and darkest-point verdicts."""
    refuse_empty(readings, "lux_no_readings", "no lux readings declared")
    refuse_negative("lux_reading_negative", "lux grid", *readings)
    _lux_bad(min_average_lux <= 0, "lux_average_not_positive",
             "minimum average lux must be positive")
    total = sum(readings)
    average_bp = total * 10000 // len(readings)
    uniformity_bp = basis_points_of(min(readings) * len(readings), total)         if total else 0
    below = sum(1 for reading in readings if reading < min_single_lux)
    verdict = ("average_below_minimum" if average_bp < min_average_lux * 10000
               else "uniformity_low" if uniformity_bp < min_uniformity_bp
               else "dark_points_present" if below
               else "uniform")
    return LuxBoard(len(readings), min(readings), max(readings), average_bp,
                    uniformity_bp, below, verdict)
