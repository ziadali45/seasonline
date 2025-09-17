"""Matchday waste diversion: recycled, composted, landfill.

Diversion rate is recycled plus composted over total waste;
landfill per attendee is stated beside it so a venue cannot
hit the rate by generating more recyclable waste while
landfill per head still rises.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("WasteBoard", "WasteLine", "WasteVenue", "waste_board")


class WasteVenue(NamedTuple):
    """Declared matchday waste streams for one venue."""

    waste_venue: str
    waste_recycled_kg: int
    waste_composted_kg: int
    waste_landfill_kg: int
    waste_attendance: int


class WasteLine(NamedTuple):
    """Diversion verdict for one venue."""

    waste_line_venue: str
    waste_line_diversion_bp: int
    waste_line_landfill_per_attendee_bp: int
    waste_line_verdict: str


class WasteBoard(NamedTuple):
    """All venues with below-target count."""

    waste_lines: tuple[WasteLine, ...]
    waste_below_target: int
    waste_landfill_kg: int


def waste_board(venues: Sequence[WasteVenue], *,
                min_diversion_bp: int = 7000) -> WasteBoard:
    """Waste diversion rate and landfill per attendee."""
    refuse_empty(venues, "waste_no_venues", "no venues declared")
    lines: list[WasteLine] = []
    below = landfill_total = 0
    for venue in venues:
        refuse_negative("waste_count_negative",
                        f"venue {venue.waste_venue!r}",
                        venue.waste_recycled_kg, venue.waste_composted_kg,
                        venue.waste_landfill_kg, venue.waste_attendance)
        total = (venue.waste_recycled_kg + venue.waste_composted_kg
                 + venue.waste_landfill_kg)
        diversion_bp = basis_points_of(
            venue.waste_recycled_kg + venue.waste_composted_kg, total)
        landfill_bp = (venue.waste_landfill_kg * 10000
                       // venue.waste_attendance
                       if venue.waste_attendance else 0)
        verdict = ("no_waste_declared" if not total
                   else "below_target" if diversion_bp < min_diversion_bp
                   else "diverting")
        below += verdict == "below_target"
        landfill_total += venue.waste_landfill_kg
        lines.append(WasteLine(venue.waste_venue, diversion_bp,
                               landfill_bp, verdict))
    lines.sort(key=lambda line: line.waste_line_diversion_bp)
    return WasteBoard(tuple(lines), below, landfill_total)
