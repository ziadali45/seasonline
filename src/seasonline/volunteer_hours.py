"""Volunteer hours concentration and burnout guard.

A volunteer corps leaning on two people for half its hours is
fragile however cheerful the total looks.  Declared hours per
volunteer are judged for concentration (top share), individual
caps and the count carrying a sustainable load.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _hours_bad
from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of

__all__ = ("HoursBoard", "HoursLine", "VolunteerHours", "hours_board")


class VolunteerHours(NamedTuple):
    """One volunteer's declared season hours and shifts."""

    hours_name: str
    hours_total: int
    hours_shifts: int


class HoursLine(NamedTuple):
    """Load verdict for one volunteer."""

    hours_line_name: str
    hours_line_total: int
    hours_line_share_bp: int
    hours_line_verdict: str


class HoursBoard(NamedTuple):
    """Corps picture: concentration and over-cap count."""

    hours_lines: tuple[HoursLine, ...]
    hours_total: int
    hours_top_two_share_bp: int
    hours_over_cap: int
    hours_verdict: str


def hours_board(volunteers: Sequence[VolunteerHours], *,
                max_hours: int = 200,
                concentration_cap_bp: int = 5000) -> HoursBoard:
    """Concentration and cap verdicts over declared hours."""
    _hours_bad(not volunteers, "hours_no_volunteers",
               "no volunteers supplied")
    _hours_bad(max_hours <= 0, "hours_cap_not_positive",
               "volunteer hour cap must be positive")
    total = 0
    for volunteer in volunteers:
        refuse_negative("hours_count_negative",
                        f"volunteer {volunteer.hours_name!r}",
                        volunteer.hours_total, volunteer.hours_shifts)
        total += volunteer.hours_total
    _hours_bad(not total, "hours_none_recorded",
               "no volunteer hours recorded")
    ordered = sorted(volunteers, key=lambda vol: -vol.hours_total)
    top_two = sum(vol.hours_total for vol in ordered[:2])
    top_two_bp = basis_points_of(top_two, total)
    lines = tuple(
        HoursLine(vol.hours_name, vol.hours_total,
                  basis_points_of(vol.hours_total, total),
                  "over_cap" if vol.hours_total > max_hours
                  else "heavy_load" if vol.hours_total > max_hours * 3 // 4
                  else "sustainable")
        for vol in ordered)
    over = sum(1 for line in lines if line.hours_line_verdict == "over_cap")
    verdict = ("concentrated" if top_two_bp > concentration_cap_bp
               else "over_cap_present" if over else "shared_load")
    return HoursBoard(lines, total, top_two_bp, over, verdict)
