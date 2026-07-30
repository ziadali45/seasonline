"""Volunteer shift scheduling for matchday and event operations.

Shifts declare a role, a window in minutes from midnight and how
many people they need; volunteers declare roles, availability
windows and a minute cap.  The roster is built greedily, scarcest
shift first, least-loaded eligible volunteer within a shift, so a
popular shift cannot take a scarce shift's only candidates and
minutes spread evenly.  Unfilled slots are named, never dropped,
and ties break on names so inputs always give the same roster.
"""

from __future__ import annotations

from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "Assignment",
    "RoleCoverage",
    "Roster",
    "Shift",
    "Unfilled",
    "Volunteer",
    "assign_roster",
    "eligible",
    "overlaps",
    "role_coverage",
    "scarcity_order",
    "shift_demand_minutes",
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


def _check_window(start: int, end: int, code: str, label: str) -> None:
    if not 0 <= start < end <= DAY_MINUTES:
        raise RefusalError(code, f"{label} window {start}..{end} is not within a day")


def _check_shift(shift: Shift) -> None:
    if not shift.name.strip():
        raise RefusalError("roster_shift_name", "shift name is empty")
    if not shift.role.strip():
        raise RefusalError("roster_shift_role", f"shift {shift.name} has no role")
    _check_window(shift.start_minute, shift.end_minute,
                  "roster_shift_window", f"shift {shift.name}")
    if shift.needed <= 0:
        raise RefusalError("roster_shift_needed", f"shift {shift.name} needs {shift.needed}")


def _check_volunteer(volunteer: Volunteer) -> None:
    if not volunteer.name.strip():
        raise RefusalError("roster_volunteer_name", "volunteer name is empty")
    if not volunteer.roles or any(not role.strip() for role in volunteer.roles):
        raise RefusalError("roster_volunteer_roles", f"{volunteer.name} has no usable role")
    if len(set(volunteer.roles)) != len(volunteer.roles):
        raise RefusalError("roster_volunteer_roles", f"{volunteer.name} repeats a role")
    if not volunteer.windows:
        raise RefusalError("roster_volunteer_windows", f"{volunteer.name} has no availability")
    for start, end in volunteer.windows:
        _check_window(start, end, "roster_volunteer_window",
                      f"volunteer {volunteer.name}")
    for (_, earlier_end), (later_start, _) in pairwise(volunteer.windows):
        if later_start < earlier_end:
            raise RefusalError("roster_volunteer_windows",
                               f"{volunteer.name} windows overlap or are unordered")
    if not 0 < volunteer.max_minutes <= DAY_MINUTES:
        raise RefusalError("roster_volunteer_cap", f"{volunteer.name} cap is not within a day")


def _check_inputs(shifts: tuple[Shift, ...],
                  volunteers: tuple[Volunteer, ...]) -> None:
    if not shifts:
        raise RefusalError("roster_no_shifts", "no shifts declared")
    if not volunteers:
        raise RefusalError("roster_no_volunteers", "no volunteers declared")
    for shift in shifts:
        _check_shift(shift)
    for volunteer in volunteers:
        _check_volunteer(volunteer)
    if len({shift.name for shift in shifts}) != len(shifts):
        raise RefusalError("roster_duplicate_shift", "shift names repeat")
    if len({volunteer.name for volunteer in volunteers}) != len(volunteers):
        raise RefusalError("roster_duplicate_volunteer", "volunteer names repeat")


def overlaps(first: Shift, second: Shift) -> bool:
    """Whether two shifts share any minute; touching ends do not."""
    _check_shift(first)
    _check_shift(second)
    return first.start_minute < second.end_minute and second.start_minute < first.end_minute


def eligible(volunteer: Volunteer, shift: Shift) -> bool:
    """Whether role and availability allow the placement at all.

    Load caps and clashes are roster state, judged in assign_roster.
    """
    _check_shift(shift)
    _check_volunteer(volunteer)
    if shift.role not in volunteer.roles:
        return False
    return any(start <= shift.start_minute and shift.end_minute <= end
               for start, end in volunteer.windows)


def scarcity_order(shifts: tuple[Shift, ...],
                   volunteers: tuple[Volunteer, ...]) -> tuple[Shift, ...]:
    """Shifts scarcest first: fewest eligible, then earliest, then name."""
    _check_inputs(shifts, volunteers)
    counts = {s.name: sum(1 for v in volunteers if eligible(v, s)) for s in shifts}
    return tuple(sorted(shifts, key=lambda s: (counts[s.name], s.start_minute, s.name)))


def assign_roster(shifts: tuple[Shift, ...],
                  volunteers: tuple[Volunteer, ...]) -> Roster:
    """Staff shifts scarcest first, least-loaded volunteer first.

    A volunteer is never placed twice on one shift, never on two
    overlapping shifts and never past their minute cap.  Assignments
    are reported in shift start/name order whatever order the greedy
    pass filled them in; unfilled slots name their shift and role.
    Fairness spread is the gap between the most- and least-loaded
    volunteer, idle volunteers counting as zero.
    """
    _check_inputs(shifts, volunteers)
    load = {volunteer.name: 0 for volunteer in volunteers}
    placed: dict[str, list[Shift]] = {volunteer.name: [] for volunteer in volunteers}
    assignments: list[Assignment] = []
    unfilled: list[Unfilled] = []
    for shift in scarcity_order(shifts, volunteers):
        taken: set[str] = set()
        for _ in range(shift.needed):
            candidates = [
                volunteer for volunteer in volunteers
                if volunteer.name not in taken
                and eligible(volunteer, shift)
                and load[volunteer.name] + shift.minutes <= volunteer.max_minutes
                and not any(overlaps(shift, other)
                            for other in placed[volunteer.name])
            ]
            if not candidates:
                break
            chosen = min(candidates,
                         key=lambda v: (load[v.name], v.name))
            taken.add(chosen.name)
            load[chosen.name] += shift.minutes
            placed[chosen.name].append(shift)
            assignments.append(Assignment(shift.name, chosen.name, shift.minutes))
        missing = shift.needed - len(taken)
        if missing:
            unfilled.append(Unfilled(shift.name, shift.role, missing))
    shift_order = {shift.name: (shift.start_minute, shift.name) for shift in shifts}
    assignments.sort(key=lambda a: (shift_order[a.shift], a.volunteer))
    unfilled.sort(key=lambda u: shift_order[u.shift])
    required = sum(shift.needed for shift in shifts)
    filled = len(assignments)
    minutes = tuple(sorted(load.items()))
    loads = [value for _, value in minutes]
    return Roster(
        assignments=tuple(assignments),
        unfilled=tuple(unfilled),
        minutes_by_volunteer=minutes,
        idle_volunteers=tuple(name for name, value in minutes if value == 0),
        required_slots=required,
        filled_slots=filled,
        coverage_bp=filled * 10_000 // required,
        fairness_spread_minutes=max(loads) - min(loads),
    )


def shift_demand_minutes(shifts: tuple[Shift, ...]) -> int:
    """Total volunteer-minutes the declared shifts ask for."""
    if not shifts:
        raise RefusalError("roster_no_shifts", "no shifts declared")
    for shift in shifts:
        _check_shift(shift)
    if len({shift.name for shift in shifts}) != len(shifts):
        raise RefusalError("roster_duplicate_shift", "shift names repeat")
    return sum(shift.minutes * shift.needed for shift in shifts)


def role_coverage(shifts: tuple[Shift, ...], roster: Roster) -> tuple[RoleCoverage, ...]:
    """Per-role coverage of a built roster, roles in name order.

    The roster must belong to these shifts: an assignment or gap
    naming an undeclared shift is refused rather than tallied under
    a role nobody declared.
    """
    if not shifts:
        raise RefusalError("roster_no_shifts", "no shifts declared")
    for shift in shifts:
        _check_shift(shift)
    if len({shift.name for shift in shifts}) != len(shifts):
        raise RefusalError("roster_duplicate_shift", "shift names repeat")
    role_of = {shift.name: shift.role for shift in shifts}
    for assignment in roster.assignments:
        if assignment.shift not in role_of:
            raise RefusalError("roster_unknown_shift",
                               f"roster names undeclared shift {assignment.shift}")
    for gap in roster.unfilled:
        if gap.shift not in role_of:
            raise RefusalError("roster_unknown_shift",
                               f"roster names undeclared shift {gap.shift}")
    required: dict[str, int] = {}
    for shift in shifts:
        required[shift.role] = required.get(shift.role, 0) + shift.needed
    filled: dict[str, int] = {}
    for assignment in roster.assignments:
        role = role_of[assignment.shift]
        filled[role] = filled.get(role, 0) + 1
    return tuple(
        RoleCoverage(role, count, filled.get(role, 0),
                     count - filled.get(role, 0),
                     filled.get(role, 0) * 10_000 // count)
        for role, count in sorted(required.items())
    )
