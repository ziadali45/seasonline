"""Schedule audits: home/away fairness, travel burden, kickoff spacing.

These audits judge a whole plan rather than placing one fixture, so they sit
beside ``scheduling_plan`` and reuse its candidate type and distance model.
Every verdict is deterministic, with ties broken by team or fixture id.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import combinations, pairwise

from seasonline.errors import require_input as _audit_check
from seasonline.scheduling_plan import (
    DistanceMap,
    FixtureCandidate,
    distance_between,
    unique_fixtures,
)


@dataclass(frozen=True, slots=True)  # home/away pattern summary for one side
class TeamFairness:
    """A *break* is two consecutive rounds on the same side of the draw."""

    team_id: int  # side this pattern belongs to
    home_count: int  # rounds played as the designated home side
    away_count: int  # rounds played as the visiting side
    longest_home_streak: int  # longest unbroken run of home rounds
    longest_away_streak: int  # longest unbroken run of away rounds
    breaks: int  # adjacent round pairs with no home/away alternation


@dataclass(frozen=True, slots=True)  # per-round slice of the fairness audit
class RoundAudit:
    """Venue clashes count home sides sharing one venue in the round."""

    round_no: int  # one-based position in the audited round list
    fixture_count: int  # pairings scheduled in this round
    venue_clashes: int  # unordered home pairs mapped to the same venue
    home_team_ids: tuple[int, ...]  # home sides in pairing order


@dataclass(frozen=True, slots=True)  # whole-schedule fairness verdict
class FairnessAudit:
    """Teams are ordered by breaks descending, then team id ascending."""

    teams: tuple[TeamFairness, ...]  # worst break count first
    rounds: tuple[RoundAudit, ...]  # in the order the rounds were given
    total_breaks: int  # sum of every side's break count
    max_streak: int  # longest home or away run by any side


@dataclass(frozen=True, slots=True)  # accumulated travel load for one side
class TravelBurden:
    """Travel is charged as a round trip from the side's home venue."""

    team_id: int  # travelling side
    total_km: int  # summed round-trip kilometres over all fixtures
    longest_leg_km: int  # largest single round trip, zero if none travelled
    travelled_legs: int  # fixtures whose venue differs from home
    away_trips: int  # fixtures played as the designated away side


@dataclass(frozen=True, slots=True)  # kickoffs closer than the allowed gap
class KickoffSpacingViolation:
    """``gap_minutes`` is next kickoff minus previous occupancy end."""

    venue_id: int  # venue where the spacing rule was breached
    pitch: int  # pitch whose turnaround is too tight
    day: date  # shared calendar day of the consecutive pair
    first_fixture_id: int  # fixture that vacates the pitch first
    second_fixture_id: int  # fixture that follows too soon after it
    gap_minutes: int  # may be negative when occupancies overlap
    required_minutes: int  # minimum gap the caller demanded


def kickoff_spacing_violations(
        scheduled: Sequence[FixtureCandidate],
        min_gap_minutes: int) -> tuple[KickoffSpacingViolation, ...]:
    """Consecutive same-pitch kickoffs closer than ``min_gap_minutes``.

    Only neighbours in kickoff order are judged, because satisfying the gap
    against the immediate predecessor satisfies it against all earlier ones.
    """
    _audit_check(min_gap_minutes >= 0, "plan_spacing_gap", f"gap {min_gap_minutes} is negative")
    unique_fixtures(scheduled)
    groups: dict[tuple[int, int, date], list[FixtureCandidate]] = {}
    for placed in scheduled:
        if placed.venue_id is not None:
            groups.setdefault((placed.venue_id, placed.pitch, placed.day), []).append(placed)
    breaches: list[KickoffSpacingViolation] = []
    for (venue, pitch, day), own in sorted(groups.items()):
        chronological = sorted(own, key=lambda f: (f.kickoff_minutes, f.fixture_id))
        for earlier, later in pairwise(chronological):
            gap = later.kickoff_minutes - earlier.end_minutes
            if gap < min_gap_minutes:
                breaches.append(KickoffSpacingViolation(venue, pitch, day, earlier.fixture_id,
                                                        later.fixture_id, gap, min_gap_minutes))
    return tuple(breaches)


def fairness_audit(rounds: Sequence[Sequence[tuple[int, int]]],
                   home_venues: Mapping[int, int] | None = None) -> FairnessAudit:
    """Audit a round-robin plan for breaks, streaks and venue sharing.

    ``rounds`` holds (home, away) pairings as produced by the circle method.
    A bye breaks any streak and never counts as a break.  With
    ``home_venues``, two home sides mapped to one venue clash that round.
    """
    _audit_check(bool(rounds), "plan_no_rounds", "a fairness audit needs at least one round")
    patterns: dict[int, list[str | None]] = {}
    audits: list[RoundAudit] = []
    for number, pairings in enumerate(rounds, start=1):
        round_teams: set[int] = set()
        for home, away in pairings:
            _audit_check(home != away, "plan_self_fixture",
                         f"round {number} pairs team {home} with itself")
            _audit_check(home not in round_teams and away not in round_teams,
                         "plan_round_duplicate",
                   f"round {number} repeats a team")
            round_teams.update((home, away))
        for side in patterns:
            if side not in round_teams:
                patterns[side].append(None)
        for home_side, away_side in pairings:
            patterns.setdefault(home_side, [None] * (number - 1)).append("H")
            patterns.setdefault(away_side, [None] * (number - 1)).append("A")
        homes = tuple(home for home, _away in pairings)
        mapped = [home_venues[h] for h in homes if home_venues is not None and h in home_venues]
        clashes = sum(1 for a, b in combinations(sorted(mapped), 2) if a == b)
        audits.append(RoundAudit(number, len(pairings), clashes, homes))
    summaries = [_summarise_pattern(side, marks) for side, marks in patterns.items()]
    ordered = tuple(sorted(summaries, key=lambda t: (-t.breaks, t.team_id)))
    longest = max((max(t.longest_home_streak, t.longest_away_streak) for t in ordered),
                  default=0)
    return FairnessAudit(ordered, tuple(audits), sum(t.breaks for t in ordered), longest)


def _summarise_pattern(team_id: int, marks: Sequence[str | None]) -> TeamFairness:
    """Collapse one side's H/A/bye sequence into counts and streaks."""
    breaks = sum(1 for a, b in pairwise(marks) if a is not None and a == b)
    streaks = {"H": 0, "A": 0}
    run_mark: str | None = None
    run_length = 0
    for mark in marks:
        run_length = run_length + 1 if mark is not None and mark == run_mark else 1
        run_mark = mark
        if mark is not None:
            streaks[mark] = max(streaks[mark], run_length)
    return TeamFairness(team_id, marks.count("H"), marks.count("A"),
                        streaks["H"], streaks["A"], breaks)


def travel_burden(itinerary: Sequence[FixtureCandidate], home_venues: Mapping[int, int],
                  distances: DistanceMap) -> tuple[TravelBurden, ...]:
    """Round-trip travel per side, heaviest burden first.

    Both sides travel from their home venue, so a home fixture staged at a
    neutral venue still costs its host the trip.  Missing venues or
    distances are refused, never guessed as zero.
    """
    unique_fixtures(itinerary)
    totals: dict[int, list[int]] = {}
    for leg_fixture in itinerary:
        _audit_check(leg_fixture.venue_id is not None, "plan_venue_missing",
               f"fixture {leg_fixture.fixture_id} has no venue")
        for side in leg_fixture.team_ids:
            _audit_check(side in home_venues, "plan_home_venue_missing",
                   f"team {side} has no home venue")
            leg = distance_between(distances, home_venues[side], leg_fixture.venue_id or 0)
            _audit_check(leg is not None, "plan_distance_missing",
                   f"no distance {home_venues[side]}-{leg_fixture.venue_id}")
            record = totals.setdefault(side, [0, 0, 0, 0])
            record[0] += 2 * (leg or 0)
            record[1] = max(record[1], 2 * (leg or 0))
            record[2] += 1 if leg else 0
            record[3] += 1 if side == leg_fixture.away_team_id else 0
    burdens = [TravelBurden(side, r[0], r[1], r[2], r[3]) for side, r in totals.items()]
    return tuple(sorted(burdens, key=lambda b: (-b.total_km, b.team_id)))
