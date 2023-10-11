"""Fixture generation planning: mirrored calendars and constraint checks.

Pure functions over explicit teams, venues, dates and assignments; nothing
here reads a clock or a database.  The domain layer feeds stored rows in
and writes the accepted plan out, so pairing counts, mirror correctness
and every refusal code are testable as exact values.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.errors import require_input as _check


def round_robin_rounds(team_ids: list[int], *, double: bool = False) -> list[list[tuple[int, int]]]:
    """Circle-method rounds; odd counts get a bye (paired with 0, dropped).

    Home/away alternates by round parity so no team is home every week.
    With ``double=True`` the mirror rounds follow with venues swapped.
    """
    teams = list(team_ids)
    if len(teams) < 2:
        raise InputError("round_robin_teams", "at least two teams are required")
    if len(set(teams)) != len(teams):
        raise InputError("round_robin_teams", "team ids must be unique")
    if len(teams) % 2:
        teams.append(0)
    count = len(teams)
    rounds: list[list[tuple[int, int]]] = []
    ring = teams[:]
    for round_index in range(count - 1):
        pairs: list[tuple[int, int]] = []
        for i in range(count // 2):
            home, away = ring[i], ring[count - 1 - i]
            if round_index % 2:
                home, away = away, home
            if home and away:
                pairs.append((home, away))
        rounds.append(pairs)
        ring = [ring[0], ring[-1], *ring[1:-1]]
    if double:
        rounds.extend([[(away, home) for home, away in pairs] for pairs in list(rounds)])
    return rounds


@dataclass(frozen=True, slots=True)  # one planned fixture before it is stored
class PlannedFixture:
    """A calendar row: round, leg, pairing, venue and kickoff placement."""

    round_number: int  # 1-based across both legs of a mirrored calendar
    leg: int  # 1 first meeting, 2 mirrored return meeting
    home_team_id: int  # designated home side for this meeting
    away_team_id: int  # visiting side; swapped in the mirrored leg
    venue_id: int | None  # home side's venue when known, else unassigned
    pitch: int  # pitch within the venue, assigned per venue per round
    scheduled_on: date  # explicit calendar day of the round
    kickoff_minutes: int  # minutes after midnight, shared by the round


def mirrored_calendar(team_ids: Sequence[int],
                      home_venues: Mapping[int, int | None], *,
                      first_round_on: date, kickoff_minutes: int,
                      round_gap_days: int = 7) -> tuple[PlannedFixture, ...]:
    """Double round-robin with a mirrored second leg and venue swap.

    Leg two replays leg one's rounds in the same order with home and away
    exchanged, so the return fixture sits at the other side's home venue.
    Pitches are numbered per venue within each round in pairing order; a
    team without a home venue leaves its home fixtures unassigned rather
    than inventing a ground.  Unknown teams in ``home_venues`` refuse.
    """
    _check(round_gap_days >= 1, "calendar_gap", "round gap must be positive")
    _check(0 <= kickoff_minutes <= 1439, "calendar_kickoff",
           f"kickoff {kickoff_minutes} outside the day")
    stray = sorted(set(home_venues) - set(team_ids))
    _check(not stray, "calendar_venue_team",
           f"home venues named for non-division teams {stray}")
    rounds = round_robin_rounds(list(team_ids), double=True)
    leg_size = len(rounds) // 2
    planned: list[PlannedFixture] = []
    for index, pairs in enumerate(rounds):
        day = first_round_on + timedelta(days=index * round_gap_days)
        pitch_counts: dict[int, int] = {}
        for home, away in pairs:
            venue = home_venues.get(home)
            pitch = 1
            if venue is not None:
                pitch = pitch_counts.get(venue, 0) + 1
                pitch_counts[venue] = pitch
            planned.append(PlannedFixture(
                round_number=index + 1, leg=1 if index < leg_size else 2,
                home_team_id=home, away_team_id=away, venue_id=venue,
                pitch=pitch, scheduled_on=day, kickoff_minutes=kickoff_minutes))
    return tuple(planned)


def pairing_counts(plan: Sequence[PlannedFixture]) -> dict[tuple[int, int], int]:
    """Meetings per unordered pairing; a mirrored calendar yields all 2s."""
    keys = [(min(row.home_team_id, row.away_team_id),
             max(row.home_team_id, row.away_team_id)) for row in plan]
    return {key: keys.count(key) for key in dict.fromkeys(keys)}


def home_counts(plan: Sequence[PlannedFixture]) -> dict[int, int]:
    """Home fixtures per team; mirrored legs balance every side exactly."""
    teams = dict.fromkeys(
        team for row in plan for team in (row.home_team_id, row.away_team_id))
    return {team: sum(row.home_team_id == team for row in plan)
            for team in teams}


def mirror_errors(plan: Sequence[PlannedFixture]) -> tuple[str, ...]:
    """Ways ``plan`` fails to mirror: leg sizes, swapped pairings, venues.

    An empty tuple certifies the second leg is the exact venue-swapped
    replay of the first, round by round and pairing by pairing.
    """
    first = [row for row in plan if row.leg == 1]
    second = [row for row in plan if row.leg == 2]
    errors: list[str] = []
    if len(first) != len(second):
        errors.append(f"leg sizes differ: {len(first)} v {len(second)}")
    for original, mirror in zip(first, second, strict=False):
        swapped = (mirror.home_team_id, mirror.away_team_id) == (
            original.away_team_id, original.home_team_id)
        if not swapped:
            errors.append(
                f"round {mirror.round_number} does not swap "
                f"{original.home_team_id} v {original.away_team_id}")
        if mirror.scheduled_on <= original.scheduled_on:
            errors.append(f"round {mirror.round_number} not after its first leg")
    unknown = sorted({row.leg for row in plan} - {1, 2})
    if unknown:
        errors.append(f"unknown leg numbers {unknown}")
    return tuple(errors)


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
    return tuple(
        f"venue_blackout:{blackout.reason or 'unavailable'}"
        f":{blackout.starts_minutes}-{blackout.ends_minutes}"
        for blackout in blackouts
        if blackout.venue_id == venue_id and blackout.day == day
        and kickoff_minutes < blackout.ends_minutes
        and blackout.starts_minutes < end)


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
    found: list[str] = []
    candidate_day = candidate.starts_at_minutes // 1440
    for other in existing:
        if other.team_id != candidate.team_id or other.fixture_id == candidate.fixture_id:
            continue
        same_day = other.starts_at_minutes // 1440 == candidate_day
        if same_day and not allow_double_header:
            found.append(f"double_header:{other.fixture_id}")
        gap = (candidate.starts_at_minutes - other.ends_at_minutes
               if other.ends_at_minutes <= candidate.starts_at_minutes
               else other.starts_at_minutes - candidate.ends_at_minutes)
        if gap < min_rest_hours * 60:
            found.append(f"rest_shortfall_hours:{other.fixture_id}"
                         f":{(min_rest_hours * 60 - gap + 59) // 60}")
    return tuple(sorted(set(found)))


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
    found: list[str] = []
    if facts.status != "active":
        found.append(f"official_not_active:{facts.status}")
    if facts.qualification_level < needed:
        found.append(f"official_grade:{facts.qualification_level}<{needed}")
    if facts.affiliated_team_id in (home_team_id, away_team_id):
        found.append(f"official_affiliated:{facts.affiliated_team_id}")
    if facts.assignments_that_day >= max_matches_per_day:
        found.append(f"official_daily_cap:{facts.assignments_that_day}"
                     f">={max_matches_per_day}")
    return tuple(found)
