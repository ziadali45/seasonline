"""Fixture constraint rules: blackouts, rest, officials, move cascades.

Pure checks over explicit placements and counted facts; the domain layer
gathers stored rows and feeds them in, so every blocker code and exact
shortfall is testable without a database or a clock.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from seasonline.errors import collect_blockers
from seasonline.errors import require_input as _check
from seasonline.verdicts import BlockerVerdict


@dataclass(frozen=True, slots=True)  # a venue window that refuses fixtures
class Blackout:
    """Venue unavailability: a whole day, or a time window within it."""

    venue_id: int  # ground the blackout applies to
    day: date  # calendar day the venue is unavailable
    starts_minutes: int = 0  # window start; 0 with end 1440 means all day
    ends_minutes: int = 1440  # exclusive window end in minutes
    reason: str = ""  # operator-facing cause, e.g. pitch maintenance

    def __post_init__(self) -> None:
        _check(0 <= self.starts_minutes < self.ends_minutes <= 1440,
               "blackout_window", f"blackout window {self.starts_minutes}"
               f"-{self.ends_minutes} is not a usable part of a day")


def blackout_blockers(venue_id: int | None, day: date, kickoff_minutes: int,
                      duration_minutes: int,
                      blackouts: Sequence[Blackout]) -> tuple[str, ...]:
    """Blackout reasons a fixture at ``venue_id`` cannot kick off then."""
    _check(duration_minutes > 0, "blackout_duration",
           "fixture duration must be positive")
    if venue_id is None:
        return ()
    end = kickoff_minutes + duration_minutes
    # Absolute minutes: a late fixture crosses midnight into the
    # next day's blackout, and an early one can hit yesterday's tail.
    return tuple(
        f"venue_blackout:{blackout.reason or 'unavailable'}"
        f":{blackout.starts_minutes}-{blackout.ends_minutes}"
        for blackout in blackouts
        if blackout.venue_id == venue_id
        and kickoff_minutes < (blackout.day - day).days * 1440
        + blackout.ends_minutes
        and (blackout.day - day).days * 1440 + blackout.starts_minutes < end)


@dataclass(frozen=True, slots=True)  # one team's fixture moment for rest maths
class TeamFixture:
    """Kickoff moment of one fixture for one side, in absolute minutes."""

    fixture_id: int  # stored or planned fixture identity
    team_id: int  # side whose rest is being measured
    starts_at_minutes: int  # day ordinal * 1440 + kickoff minutes
    ends_at_minutes: int  # starts plus match and turnaround occupancy


def absolute_minutes(day: date, kickoff_minutes: int) -> int:
    """Comparable moment for a date+kickoff pair without a clock."""
    return day.toordinal() * 1440 + kickoff_minutes


def rest_blockers(candidate: TeamFixture, existing: Sequence[TeamFixture], *,
                  min_rest_hours: int,
                  allow_double_header: bool = False) -> tuple[str, ...]:
    """Rest and same-day blockers for one side's proposed fixture.

    ``min_rest_hours`` counts whole hours between the end of one fixture
    and the kickoff of the next; a second fixture on the same calendar
    day is a double-header and refuses unless explicitly allowed, even
    when the rest rule alone would pass.
    """
    _check(min_rest_hours >= 0, "rest_hours_negative",
           "minimum rest hours cannot be negative")
    rest_reasons: list[str] = []
    candidate_day = candidate.starts_at_minutes // 1440
    for other in [item for item in existing
                  if item.team_id == candidate.team_id
                  and item.fixture_id != candidate.fixture_id]:
        same_day = other.starts_at_minutes // 1440 == candidate_day
        if same_day and not allow_double_header:
            rest_reasons.append(f"double_header:{other.fixture_id}")
        gap = (candidate.starts_at_minutes - other.ends_at_minutes
               if other.ends_at_minutes <= candidate.starts_at_minutes
               else other.starts_at_minutes - candidate.ends_at_minutes)
        if gap < min_rest_hours * 60:
            rest_reasons.append(f"rest_shortfall_hours:{other.fixture_id}"
                         f":{(min_rest_hours * 60 - gap + 59) // 60}")
    return tuple(sorted(set(rest_reasons)))


# Minimum qualification level by division tier and assignment role.
# Tier 1 is the top flight; assistants and fourth officials grade one and
# two levels below the referee, floored at level 1 for every role.
_ROLE_LEVEL_OFFSET = {"referee": 0, "assistant-1": 1, "assistant-2": 1,
                      "fourth-official": 2, "assessor": 0}


def required_official_level(division_tier: int, assignment_role: str) -> int:
    """Grade floor for ``assignment_role`` in a tier-``division_tier`` game."""
    _check(1 <= division_tier <= 20, "official_tier",
           f"division tier {division_tier} outside 1..20")
    offset = _ROLE_LEVEL_OFFSET.get(assignment_role)
    _check(offset is not None, "official_role",
           f"unknown assignment role {assignment_role!r}")
    return max(1, 6 - division_tier - (offset or 0))


@dataclass(frozen=True, slots=True)  # one official's facts for a fixture check
class OfficialFacts:
    """Stored official state plus same-day load, gathered by the domain."""

    official_id: int  # candidate official identity
    status: str  # only active officials may be appointed
    qualification_level: int  # graded level, 1..10 in the catalogue
    affiliated_team_id: int | None  # club affiliation, if declared
    assignments_that_day: int  # live assignments already held that day


def official_blockers(facts: OfficialFacts, *, division_tier: int,
                      assignment_role: str, home_team_id: int,
                      away_team_id: int,
                      max_matches_per_day: int = 2) -> tuple[str, ...]:
    """Every reason this official cannot take this fixture role.

    Grade, affiliation and daily-load rules accumulate; the domain layer
    adds fixture-specific conflicts (role taken, time overlap) beside
    these, so an operator sees the full refusal list at once.
    """
    _check(max_matches_per_day >= 1, "official_daily_cap",
           "daily match cap must be at least one")
    needed = required_official_level(division_tier, assignment_role)
    return tuple(collect_blockers((
        (facts.status != "active", f"official_not_active:{facts.status}"),
        (facts.qualification_level < needed,
         f"official_grade:{facts.qualification_level}<{needed}"),
        (facts.affiliated_team_id in (home_team_id, away_team_id),
         f"official_affiliated:{facts.affiliated_team_id}"),
        (facts.assignments_that_day >= max_matches_per_day,
         f"official_daily_cap:{facts.assignments_that_day}>={max_matches_per_day}"),
    )))


@dataclass(frozen=True, slots=True)  # a stored fixture as cascade input
class CascadeFixture:
    """Fixture placement plus its appointed officials, for move planning."""

    fixture_id: int  # stored fixture identity
    home_team_id: int  # designated home side
    away_team_id: int  # visiting side
    venue_id: int | None  # assigned venue, if any
    pitch: int  # pitch within the venue
    day: date  # scheduled calendar day
    kickoff_minutes: int  # minutes after midnight
    official_ids: tuple[int, ...] = ()  # live appointed officials


@dataclass(frozen=True, slots=True)  # verdict on moving one fixture
class CascadePlan(BlockerVerdict):
    """Blockers at the new slot, downstream fixtures touched, who to tell."""

    fixture_id: int  # fixture proposed for moving
    affected: tuple[tuple[int, tuple[str, ...]], ...]  # fixture -> reasons
    notify_team_ids: tuple[int, ...]  # both sides plus affected sides
    notify_official_ids: tuple[int, ...]  # appointed officials touched
    notify_venue_ids: tuple[int, ...]  # old and new venues, when assigned


def reschedule_cascade(moving: CascadeFixture, *, new_day: date,
                       new_kickoff_minutes: int, new_venue_id: int | None,
                       new_pitch: int, calendar: Sequence[CascadeFixture],
                       duration_minutes: int, min_rest_hours: int,
                       blackouts: Sequence[Blackout] = (),
                       cascade_days: int = 14) -> CascadePlan:
    """Plan moving ``moving`` without writing: blockers and downstream cost.

    The new slot is checked for venue blackouts, pitch clashes, team
    double-headers and rest shortfalls against every other fixture.
    Downstream fixtures sharing a team or official within ``cascade_days``
    of the new day, or the venue on the new day, are listed as affected
    with cascade_reasons, and the notification audience is derived from them.
    """
    _check(cascade_days >= 0, "cascade_window", "cascade window is negative")
    _check(new_pitch >= 1, "cascade_pitch", "pitch must be positive")
    others = [row for row in calendar if row.fixture_id != moving.fixture_id]
    blockers = list(blackout_blockers(new_venue_id, new_day,
                                      new_kickoff_minutes, duration_minutes,
                                      blackouts))
    new_start = absolute_minutes(new_day, new_kickoff_minutes)
    for side in (moving.home_team_id, moving.away_team_id):
        candidate = TeamFixture(moving.fixture_id, side, new_start,
                                new_start + duration_minutes)
        existing = [TeamFixture(row.fixture_id, side,
                                absolute_minutes(row.day, row.kickoff_minutes),
                                absolute_minutes(row.day, row.kickoff_minutes)
                                + duration_minutes)
                    for row in others
                    if side in (row.home_team_id, row.away_team_id)]
        blockers.extend(f"team{side}:{reason}" for reason in
                        rest_blockers(candidate, existing,
                                      min_rest_hours=min_rest_hours))
    affected: list[tuple[int, tuple[str, ...]]] = []
    for row in others:
        cascade_reasons: list[str] = []
        shared_teams = {moving.home_team_id, moving.away_team_id} & {
            row.home_team_id, row.away_team_id}
        near = abs((row.day - new_day).days) <= cascade_days
        if shared_teams and near:
            cascade_reasons.append("shared_team:" + ",".join(
                str(team) for team in sorted(shared_teams)))
        shared_officials = set(moving.official_ids) & set(row.official_ids)
        if shared_officials and near:
            cascade_reasons.append("shared_official:" + ",".join(
                str(official) for official in sorted(shared_officials)))
        if (new_venue_id is not None and row.venue_id == new_venue_id
                and row.day == new_day):
            cascade_reasons.append("same_venue_day")
            overlap = (new_kickoff_minutes < row.kickoff_minutes + duration_minutes
                       and row.kickoff_minutes < new_kickoff_minutes + duration_minutes)
            if row.pitch == new_pitch and overlap:
                blockers.append(f"venue_pitch_booked:{row.fixture_id}")
        if cascade_reasons:
            affected.append((row.fixture_id, tuple(cascade_reasons)))
    affected.sort()
    by_id = {row.fixture_id: row for row in others}
    notify_teams = {moving.home_team_id, moving.away_team_id}
    notify_officials = set(moving.official_ids)
    for fixture_id, _reasons in affected:
        touched = by_id[fixture_id]
        notify_teams.update((touched.home_team_id, touched.away_team_id))
        notify_officials.update(touched.official_ids)
    venues = {venue for venue in (moving.venue_id, new_venue_id)
              if venue is not None}
    return CascadePlan(moving.fixture_id, tuple(affected),
                       tuple(sorted(notify_teams)),
                       tuple(sorted(notify_officials)),
                       tuple(sorted(venues)),
                       blockers=tuple(sorted(set(blockers))))
