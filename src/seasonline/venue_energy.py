"""Venue energy intensity per declared matchday.

Energy is judged as kilowatt-hours per attendee so a big
crowd cannot hide an inefficient building, and renewable
share is stated beside intensity: a venue can be efficient
but fossil-heavy, or renewable but wasteful, and the board
keeps those verdicts separate per venue.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("EnergyBoard", "EnergyLine", "EnergyVenue", "energy_board")


class EnergyVenue(NamedTuple):
    """Declared matchday energy facts for one venue."""

    energy_venue: str
    energy_kwh: int
    energy_renewable_kwh: int
    energy_attendance: int


class EnergyLine(NamedTuple):
    """Intensity and renewable verdicts for one venue."""

    energy_line_venue: str
    energy_line_kwh_per_attendee_bp: int
    energy_line_renewable_bp: int
    energy_line_verdict: str


class EnergyBoard(NamedTuple):
    """All venues with inefficient count."""

    energy_lines: tuple[EnergyLine, ...]
    energy_inefficient: int
    energy_total_kwh: int


def energy_board(venues: Sequence[EnergyVenue], *,
                 max_kwh_per_attendee_bp: int = 200,
                 min_renewable_bp: int = 5000) -> EnergyBoard:
    """Energy intensity and renewable share per venue."""
    refuse_empty(venues, "energy_no_venues", "no venues declared")
    lines: list[EnergyLine] = []
    inefficient = total_kwh = 0
    for venue in venues:
        refuse_negative("energy_count_negative",
                        f"venue {venue.energy_venue!r}",
                        venue.energy_kwh, venue.energy_renewable_kwh,
                        venue.energy_attendance)
        per_attendee_bp = (venue.energy_kwh * 10000
                           // venue.energy_attendance
                           if venue.energy_attendance else 0)
        renewable_bp = basis_points_of(venue.energy_renewable_kwh,
                                       venue.energy_kwh)
        verdict = ("no_attendance" if not venue.energy_attendance
                   else "inefficient"
                   if per_attendee_bp > max_kwh_per_attendee_bp
                   else "fossil_heavy" if renewable_bp < min_renewable_bp
                   else "efficient_renewable")
        inefficient += verdict == "inefficient"
        total_kwh += venue.energy_kwh
        lines.append(EnergyLine(venue.energy_venue, per_attendee_bp,
                                renewable_bp, verdict))
    lines.sort(key=lambda line: -line.energy_line_kwh_per_attendee_bp)
    return EnergyBoard(tuple(lines), inefficient, total_kwh)
