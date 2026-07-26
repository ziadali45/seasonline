"""Volunteer shift scheduling for matchday and event operations.

Shifts declare a role, a window in minutes from midnight and how
many people they need; volunteers declare the roles they can fill,
the windows they are available in and a cap on total minutes.  The
roster is built greedily, scarcest shift first -- the shift with the
fewest eligible volunteers is staffed before a popular one can take
its only candidates -- and within a shift the least-loaded eligible
volunteer is chosen, so minutes spread evenly instead of piling on
whoever is listed first.  Slots that cannot be filled are named in
the result, never silently dropped, and every tie breaks on names
so the same inputs always produce the same roster.
"""

from __future__ import annotations

from typing import NamedTuple

__all__ = (
    "Assignment",
    "RoleCoverage",
    "Roster",
    "Shift",
    "Unfilled",
    "Volunteer",
)

DAY_MINUTES = 1_440


class Shift(NamedTuple):
    """One shift needing ``needed`` volunteers of ``role``."""

    name: str
    role: str
    start_minute: int
    end_minute: int
    needed: int

    @property
    def minutes(self) -> int:
        return self.end_minute - self.start_minute


class Volunteer(NamedTuple):
    """One volunteer: roles, availability windows, minute cap."""

    name: str
    roles: tuple[str, ...]
    windows: tuple[tuple[int, int], ...]
    max_minutes: int


class Assignment(NamedTuple):
    """One volunteer placed on one shift."""

    shift: str
    volunteer: str
    minutes: int


class Unfilled(NamedTuple):
    """Slots on one shift nobody eligible could take."""

    shift: str
    role: str
    missing: int


class Roster(NamedTuple):
    """A built roster: placements, gaps, load and fairness."""

    assignments: tuple[Assignment, ...]
    unfilled: tuple[Unfilled, ...]
    minutes_by_volunteer: tuple[tuple[str, int], ...]
    idle_volunteers: tuple[str, ...]
    required_slots: int
    filled_slots: int
    coverage_bp: int
    fairness_spread_minutes: int


class RoleCoverage(NamedTuple):
    """Required, filled and missing slots for one role."""

    role: str
    required: int
    filled: int
    missing: int
    coverage_bp: int
