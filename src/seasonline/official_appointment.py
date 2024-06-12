"""Appointment gates: grade against tier, and declared conflicts.

Pure functions over caller-supplied grades, clubs and declarations.
The grade floor itself lives in ``fixture_constraints`` (one home);
this module adds what appointment planning needs around it: headroom
against the floor, the tiers a grade may cover, and conflict-of-
interest declarations whose cooling-off period has not yet run.
A declared conflict blocks until its cooling-off ends; it is never
waived silently because the match is short of officials.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _appoint_bad
from seasonline.fixture_constraints import required_official_level
from seasonline.timeutil import parse_date

CONFLICT_RELATIONS = ("member", "family", "former-player", "employee", "sponsor")


def _checked_grade(grade: int) -> int:
    """Grade in the catalogue's 1..10 range, refused outside it."""
    _appoint_bad(not 1 <= grade <= 10, "appointment_grade_range",
                 "official grade must lie in 1..10")
    return grade


class ConflictDeclaration(NamedTuple):
    """One declared club interest; ``ended_on`` is None while it lasts."""

    declaration_club: str
    declaration_relation: str
    declaration_ended_on: str | None = None


class AppointmentGate(NamedTuple):
    """Eligibility of one graded official for one tier and role."""

    gate_required_level: int
    gate_headroom: int
    gate_eligible: bool
    gate_blockers: tuple[str, ...]
    gate_development: bool


def eligible_tiers(grade: int, assignment_role: str, *,
                   max_tier: int = 10) -> tuple[int, ...]:
    """Tiers whose grade floor ``grade`` meets for ``assignment_role``.

    Tier 1 is the top flight and carries the highest floor, so the
    eligible set is a suffix of the tier range; an official graded
    below every floor still covers the lowest tiers, whose floor is
    1, which is where new officials earn observed matches.
    """
    _checked_grade(grade)
    _appoint_bad(not 1 <= max_tier <= 20, "appointment_max_tier",
                 "maximum tier must lie in 1..20")
    return tuple(tier for tier in range(1, max_tier + 1)
                 if grade >= required_official_level(tier, assignment_role))


def _conflict_blockers(declarations: Sequence[ConflictDeclaration], *,
                       match_clubs: tuple[str, str], match_on: str,
                       cooling_off_days: int) -> tuple[str, ...]:
    """Declarations still cooling off against either match club."""
    match_day = parse_date(match_on, field="match_on")
    conflict_blockers: list[str] = []
    for declaration in declarations:
        _appoint_bad(not declaration.declaration_club.strip(),
                     "appointment_conflict_club",
                     "declared conflict club must be non-blank")
        _appoint_bad(declaration.declaration_relation not in CONFLICT_RELATIONS,
                     "appointment_conflict_relation",
                     f"conflict relation must be one of {CONFLICT_RELATIONS}")
        if declaration.declaration_club not in match_clubs:
            pass  # an interest in a third club does not touch this match
        elif declaration.declaration_ended_on is None:
            conflict_blockers.append(f"conflict_current:{declaration.declaration_club}"
                            f":{declaration.declaration_relation}")
        if declaration.declaration_club in match_clubs \
                and declaration.declaration_ended_on is not None:
            ended_day = parse_date(declaration.declaration_ended_on,
                                   field="declaration_ended_on")
            _appoint_bad(ended_day > match_day, "appointment_conflict_future",
                         "a conflict cannot end after the match it affects")
            cooled_days = (match_day - ended_day).days
            if cooled_days < cooling_off_days:
                conflict_blockers.append(
                    f"conflict_cooling_off:{declaration.declaration_club}"
                    f":{cooling_off_days - cooled_days}d_left")
    return tuple(conflict_blockers)


def appointment_gate(grade: int, *, division_tier: int,
                     assignment_role: str, home_club: str, away_club: str,
                     match_on: str,
                     declarations: Sequence[ConflictDeclaration] = (),
                     cooling_off_days: int = 365) -> AppointmentGate:
    """Judge one appointment: grade floor plus declared conflicts.

    ``gate_development`` marks an appointment at least three grades
    above the floor in a lower tier -- legal, but the panel should
    know a senior official is covering a development fixture while
    harder matches may go short.  Cooling-off runs from the day the
    interest ended; the day it completes is clear.
    """
    _checked_grade(grade)
    _appoint_bad(not home_club.strip() or not away_club.strip(),
                 "appointment_club_blank", "match clubs must be named")
    _appoint_bad(home_club == away_club, "appointment_clubs_same",
                 "a match needs two different clubs")
    _appoint_bad(not 0 <= cooling_off_days <= 3650,
                 "appointment_cooling_off",
                 "cooling-off must lie in 0..3650 days")
    required_level = required_official_level(division_tier, assignment_role)
    headroom = grade - required_level
    gate_blockers = (
        (f"grade_below_floor:{grade}<{required_level}",) if headroom < 0 else ()
    ) + _conflict_blockers(declarations, match_clubs=(home_club, away_club),
                           match_on=match_on,
                           cooling_off_days=cooling_off_days)
    return AppointmentGate(
        gate_required_level=required_level, gate_headroom=headroom,
        gate_eligible=not gate_blockers, gate_blockers=gate_blockers,
        gate_development=headroom >= 3 and division_tier >= 4)
