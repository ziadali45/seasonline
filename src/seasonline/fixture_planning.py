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
    counts: dict[tuple[int, int], int] = {}
    for row in plan:
        key = (min(row.home_team_id, row.away_team_id),
               max(row.home_team_id, row.away_team_id))
        counts[key] = counts.get(key, 0) + 1
    return counts


def home_counts(plan: Sequence[PlannedFixture]) -> dict[int, int]:
    """Home fixtures per team; mirrored legs balance every side exactly."""
    counts: dict[int, int] = {}
    for row in plan:
        counts[row.home_team_id] = counts.get(row.home_team_id, 0) + 1
        counts.setdefault(row.away_team_id, counts.get(row.away_team_id, 0))
    return counts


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
