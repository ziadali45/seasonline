"""Fan travel mode share and matchday footprint.

Supporter travel is declared by mode with headcount and
average distance; emissions use the same declared factors
as team travel, and car share above a declared cap is named
because parking and congestion follow the same number.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _fan_bad
from seasonline.money import basis_points_of
from seasonline.travel_emissions import MODE_FACTORS_GRAMS

__all__ = ("FanTravelBoard", "FanTravelLine", "FanTravelMode",
           "fan_travel_board")

FAN_FACTORS_GRAMS = {**MODE_FACTORS_GRAMS, "walk": 0, "cycle": 0,
                     "bus": 60}


class FanTravelMode(NamedTuple):
    """Declared supporter headcount for one mode."""

    fan_mode: str
    fan_supporters: int
    fan_average_km: int


class FanTravelLine(NamedTuple):
    """Mode share and emissions for one mode."""

    fan_line_mode: str
    fan_line_share_bp: int
    fan_line_kg: int
    fan_line_verdict: str


class FanTravelBoard(NamedTuple):
    """All modes with car share and total footprint."""

    fan_lines: tuple[FanTravelLine, ...]
    fan_car_share_bp: int
    fan_total_kg: int
    fan_verdict: str


def fan_travel_board(modes: Sequence[FanTravelMode], *,
                     max_car_share_bp: int = 4000) -> FanTravelBoard:
    """Supporter mode share and travel footprint."""
    refuse_empty(modes, "fan_travel_no_modes",
                 "no travel modes declared")
    total_supporters = 0
    for mode in modes:
        _fan_bad(mode.fan_mode not in FAN_FACTORS_GRAMS,
                 "fan_travel_mode_unknown",
                 f"mode {mode.fan_mode!r} has no declared factor")
        refuse_negative("fan_travel_count_negative",
                        f"mode {mode.fan_mode!r}",
                        mode.fan_supporters, mode.fan_average_km)
        total_supporters += mode.fan_supporters
    lines: list[FanTravelLine] = []
    car_share_bp = total_kg = 0
    for mode in modes:
        share_bp = basis_points_of(mode.fan_supporters, total_supporters)
        kg = (mode.fan_supporters * mode.fan_average_km
              * FAN_FACTORS_GRAMS[mode.fan_mode] // 1000)
        total_kg += kg
        if mode.fan_mode == "car":
            car_share_bp = share_bp
        verdict = ("car_dominant"
                   if mode.fan_mode == "car"
                   and share_bp > max_car_share_bp
                   else "declared")
        lines.append(FanTravelLine(mode.fan_mode, share_bp, kg, verdict))
    lines.sort(key=lambda line: -line.fan_line_share_bp)
    verdict = ("car_share_over_cap" if car_share_bp > max_car_share_bp
               else "mode_share_balanced")
    return FanTravelBoard(tuple(lines), car_share_bp, total_kg, verdict)
