"""Venue water use: consumption, recycling, pitch irrigation.

Water is judged per attendee for buildings and per pitch
for irrigation separately; recycled share is stated so a
venue cannot meet its target by under-watering the pitch
while wasting water in the stands.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("WaterBoard", "WaterLine", "WaterVenue", "water_board")


class WaterVenue(NamedTuple):
    """Declared water facts for one venue."""

    water_venue: str
    water_litres: int
    water_recycled_litres: int
    water_attendance: int
    water_pitches: int
    water_irrigation_litres: int


class WaterLine(NamedTuple):
    """Water verdicts for one venue."""

    water_line_venue: str
    water_line_litres_per_attendee_bp: int
    water_line_recycled_bp: int
    water_line_irrigation_per_pitch: int
    water_line_verdict: str


class WaterBoard(NamedTuple):
    """All venues with high-use count."""

    water_lines: tuple[WaterLine, ...]
    water_high_use: int
    water_total_litres: int


def water_board(venues: Sequence[WaterVenue], *,
                max_litres_per_attendee_bp: int = 150000,
                min_recycled_bp: int = 2000) -> WaterBoard:
    """Water intensity and recycled share per venue."""
    refuse_empty(venues, "water_no_venues", "no venues declared")
    lines: list[WaterLine] = []
    high_use = total = 0
    for venue in venues:
        refuse_negative("water_count_negative",
                        f"venue {venue.water_venue!r}",
                        venue.water_litres, venue.water_recycled_litres,
                        venue.water_attendance, venue.water_pitches,
                        venue.water_irrigation_litres)
        per_attendee_bp = (venue.water_litres * 10000
                           // venue.water_attendance
                           if venue.water_attendance else 0)
        recycled_bp = basis_points_of(venue.water_recycled_litres,
                                      venue.water_litres)
        per_pitch = (venue.water_irrigation_litres // venue.water_pitches
                     if venue.water_pitches else 0)
        verdict = ("high_use"
                   if per_attendee_bp > max_litres_per_attendee_bp
                   else "low_recycling" if recycled_bp < min_recycled_bp
                   else "sustainable")
        high_use += verdict == "high_use"
        total += venue.water_litres
        lines.append(WaterLine(venue.water_venue, per_attendee_bp,
                               recycled_bp, per_pitch, verdict))
    lines.sort(key=lambda line: -line.water_line_litres_per_attendee_bp)
    return WaterBoard(tuple(lines), high_use, total)
