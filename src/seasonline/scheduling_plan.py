"""Fixture candidates, rest and venue checks, and postponement ranking.

Deterministic functions of explicit candidates and dates; nothing reads a
clock or a database.  Invalid shapes raise ``InputError`` with a stable code
instead of being clamped, and every ordering ends in an explicit tie-break.
Fairness, travel and kickoff-spacing audits live in ``scheduling_audit``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import combinations, pairwise

from seasonline.errors import require_input as _plan_check

DistanceMap = Mapping[tuple[int, int], int]


@dataclass(frozen=True, slots=True)  # a proposed or already-placed fixture
class FixtureCandidate:
    """One fixture slot; ``kickoff_minutes`` counts from local midnight."""

    fixture_id: int  # caller-stable identity used in every report below
    home_team_id: int  # designated home side, even at a neutral venue
    away_team_id: int  # visiting side; must differ from the home side
    venue_id: int | None  # None means the venue is not yet assigned
    pitch: int  # pitch number within the venue, starting at one
    day: date  # explicit calendar day; no implicit "today" anywhere
    kickoff_minutes: int  # minutes after midnight, 0..1439
    duration_minutes: int  # pitch occupancy, including turnaround if desired
    round_no: int = 0  # zero marks a fixture outside the round structure

    def __post_init__(self) -> None:  # refuse unusable candidate shapes
        _plan_check(self.home_team_id != self.away_team_id, "plan_self_fixture",
               f"fixture {self.fixture_id} is a self-match")
        _plan_check(0 <= self.kickoff_minutes <= 1439, "plan_kickoff_range",
               f"kickoff {self.kickoff_minutes} out of range")
        _plan_check(0 < self.duration_minutes <= 1440 - self.kickoff_minutes, "plan_duration",
               f"fixture {self.fixture_id} overruns its day")
        _plan_check(self.pitch >= 1, "plan_pitch", f"pitch {self.pitch} is not positive")
        _plan_check(self.round_no >= 0, "plan_round_no", f"round {self.round_no} is negative")

    @property  # exclusive occupancy end
    def end_minutes(self) -> int:
        """Exclusive end of pitch occupancy on ``day``."""
        return self.kickoff_minutes + self.duration_minutes

    @property  # both participants, home first
    def team_ids(self) -> tuple[int, int]:
        """Both participants, home first, for membership scans."""
        return (self.home_team_id, self.away_team_id)


@dataclass(frozen=True, slots=True)  # one breach of the clear-days rule
class RestViolation:
    """``shortfall_days`` clear days are missing between two fixtures."""

    team_id: int  # side whose rest was squeezed
    first_fixture_id: int  # earlier fixture of the consecutive pair
    second_fixture_id: int  # later fixture of the consecutive pair
    clear_days: int  # whole days between match days, -1 when same day
    required_days: int  # minimum clear days the caller demanded
    shortfall_days: int  # required minus clear; always positive here


@dataclass(frozen=True, slots=True)  # two fixtures sharing one pitch window
class VenueClash:
    """Overlapping occupancy of a single venue pitch on a single day."""

    venue_id: int  # venue whose pitch is double-booked
    pitch: int  # contested pitch within that venue
    first_fixture_id: int  # earlier-kicking fixture of the clashing pair
    second_fixture_id: int  # later-kicking fixture of the clashing pair
    overlap_minutes: int  # shared occupancy, always positive


@dataclass(frozen=True, slots=True)  # one possible new home for a postponement
class SlotCandidate:
    """A candidate date, kickoff and pitch for a postponed fixture."""

    day: date  # proposed replacement day
    kickoff_minutes: int  # proposed kickoff, minutes after midnight
    venue_id: int  # proposed venue; postponements need a concrete venue
    pitch: int  # proposed pitch within that venue


@dataclass(frozen=True, slots=True)  # scored verdict on one candidate slot
class SlotAssessment:
    """Feasible slots carry no reasons; infeasible ones name every blocker."""

    slot: SlotCandidate  # the candidate this verdict describes
    feasible: bool  # True only when ``reasons`` is empty
    score: int  # higher is kinder; only comparable within one ranking
    reasons: tuple[str, ...]  # stable blocker codes, sorted for determinism
    rest_margin_days: int | None  # spare clear days, None if no neighbour
    travel_km: int  # combined round-trip travel for both sides


def unique_fixtures(fixtures: Sequence[FixtureCandidate]) -> None:
    """Refuse duplicate fixture ids, which would corrupt every report."""
    seen: set[int] = set()
    for planned_fixture in fixtures:
        _plan_check(planned_fixture.fixture_id not in seen, "plan_duplicate_fixture",
               f"planned_fixture {planned_fixture.fixture_id} repeated")
        seen.add(planned_fixture.fixture_id)


def distance_between(distances: DistanceMap, origin: int, target: int) -> int | None:
    """Symmetric distance lookup; ``None`` when the pair is unrecorded."""
    distance = (0 if origin == target else
                distances.get((origin, target), distances.get((target, origin))))
    _plan_check(distance is None or distance >= 0, "plan_distance_negative",
           f"distance {origin}-{target} is negative")
    return distance


def _require_rest_rule(min_rest_days: int, context: str) -> None:
    """Refuse a negative clear-days rule for ``context``."""
    _plan_check(min_rest_days >= 0, "plan_rest_days",
                f"{context} rest rule {min_rest_days} is negative")


def rest_day_violations(fixtures: Sequence[FixtureCandidate],
                        min_rest_days: int) -> tuple[RestViolation, ...]:
    """Consecutive-fixture rest breaches, worst shortfall first.

    ``min_rest_days`` counts whole clear days between match days, so Monday
    to Thursday satisfies a two-day rule.  Only consecutive fixtures per team
    are compared: a breach is always witnessed by a neighbouring pair.
    """
    _require_rest_rule(min_rest_days, "rest audit")
    unique_fixtures(fixtures)
    by_team: dict[int, list[FixtureCandidate]] = {}
    for candidate in fixtures:
        for side in candidate.team_ids:
            by_team.setdefault(side, []).append(candidate)
    found: list[RestViolation] = []
    for side, own in by_team.items():
        ordered = sorted(own, key=lambda f: (f.day, f.kickoff_minutes, f.fixture_id))
        for earlier, later in pairwise(ordered):
            clear = (later.day - earlier.day).days - 1
            if clear < min_rest_days:
                found.append(RestViolation(side, earlier.fixture_id, later.fixture_id,
                                           clear, min_rest_days, min_rest_days - clear))
    return tuple(sorted(found, key=lambda v: (-v.shortfall_days, v.team_id,
                                              v.first_fixture_id, v.second_fixture_id)))


def venue_double_bookings(candidates: Sequence[FixtureCandidate]) -> tuple[VenueClash, ...]:
    """Every overlapping pair on one venue pitch, by venue then fixture id.

    Fixtures without an assigned venue cannot clash and are skipped rather
    than treated as sharing a phantom venue; back-to-back occupancy is fine.
    """
    unique_fixtures(candidates)
    placed = sorted((f for f in candidates if f.venue_id is not None),
                    key=lambda f: (f.day, f.kickoff_minutes, f.fixture_id))
    clashes: list[VenueClash] = []
    for left, right in combinations(placed, 2):
        same_pitch = (left.venue_id, left.pitch, left.day) == (right.venue_id, right.pitch,
                                                                right.day)
        overlap = min(left.end_minutes, right.end_minutes) - right.kickoff_minutes
        if same_pitch and overlap > 0 and left.venue_id is not None:
            clashes.append(VenueClash(left.venue_id, left.pitch, left.fixture_id,
                                      right.fixture_id, overlap))
    return tuple(sorted(clashes, key=lambda c: (c.venue_id, c.pitch,
                                                c.first_fixture_id, c.second_fixture_id)))


def rank_postponement_slots(
        postponed: FixtureCandidate, calendar: Sequence[FixtureCandidate],
        slots: Sequence[SlotCandidate], *, min_rest_days: int,
        home_venues: Mapping[int, int] | None = None,
        distances: DistanceMap | None = None) -> tuple[SlotAssessment, ...]:
    """Rank replacement slots for ``postponed`` against the live calendar.

    A slot is infeasible when its pitch is occupied, either side already
    plays that day, or the clear-days rule would break; every blocker is
    named.  Feasible scores reward spare rest (four points per spare clear
    day, capped at ten) and charge one point per five travel kilometres.
    Feasible slots rank by score, infeasible ones follow in date order.
    Supplying only one of ``home_venues``/``distances`` is refused.
    """
    _require_rest_rule(min_rest_days, "postponement")
    _plan_check(bool(slots), "plan_no_slots", "at least one candidate slot is required")
    _plan_check(len(set(slots)) == len(slots), "plan_duplicate_slot", "slots must be distinct")
    _plan_check((home_venues is None) == (distances is None), "plan_travel_model",
           "home venues and distances come together")
    others = [f for f in calendar if f.fixture_id != postponed.fixture_id]
    unique_fixtures(others)
    assessed = [_assess_slot(postponed, others, slot, min_rest_days, home_venues, distances)
                for slot in slots]
    return tuple(sorted(assessed, key=lambda a: (not a.feasible,
                                                  -a.score if a.feasible else 0, a.slot.day,
                                                  a.slot.kickoff_minutes, a.slot.venue_id,
                                                  a.slot.pitch)))


def _assess_slot(postponed: FixtureCandidate, others: Sequence[FixtureCandidate],
                 slot: SlotCandidate, min_rest_days: int,
                 home_venues: Mapping[int, int] | None,
                 distances: DistanceMap | None) -> SlotAssessment:
    """Score one slot; blockers accumulate instead of failing fast."""
    slot_end = slot.kickoff_minutes + postponed.duration_minutes
    _plan_check(0 <= slot.kickoff_minutes <= 1439 and slot.pitch >= 1 and slot_end <= 1440,
           "plan_slot_shape", f"slot {slot} has an unusable kickoff or pitch")
    slot_reasons: list[str] = []
    margins: list[int] = []
    for other in others:
        shares_pitch = (other.venue_id, other.pitch, other.day) == (slot.venue_id, slot.pitch,
                                                                    slot.day)
        if shares_pitch and other.kickoff_minutes < slot_end \
                and slot.kickoff_minutes < other.end_minutes:
            slot_reasons.append(f"venue_booked:{other.fixture_id}")
        for side in postponed.team_ids:
            if side in other.team_ids:
                gap_days = abs((slot.day - other.day).days)
                if gap_days == 0:
                    slot_reasons.append(f"team_busy:{side}:{other.fixture_id}")
                elif gap_days - 1 < min_rest_days:
                    slot_reasons.append(f"rest_shortfall:{side}:{min_rest_days - gap_days + 1}")
                margins.append(gap_days - 1 - min_rest_days)
    travel, unknown = _slot_travel(postponed, slot, home_venues, distances)
    margin = min(margins) if margins else None
    spare = min(margin, 10) if margin is not None else 10
    return SlotAssessment(slot, not (slot_reasons + unknown), 100 + 4 * spare - travel // 5,
                          tuple(sorted(set(slot_reasons + unknown))), margin, travel)


def _slot_travel(postponed: FixtureCandidate, slot: SlotCandidate,
                 venues: Mapping[int, int] | None,
                 distances: DistanceMap | None) -> tuple[int, list[str]]:
    """Combined round-trip kilometres, or named reasons they are unknown."""
    if venues is None or distances is None:
        return 0, []
    total = 0
    unknown: list[str] = []
    for traveller in postponed.team_ids:
        origin = venues.get(traveller)
        leg = None if origin is None else distance_between(distances, origin, slot.venue_id)
        if leg is None:
            unknown.append(f"distance_unknown:{traveller}:{slot.venue_id}")
        if leg is not None:
            total += 2 * leg
    return total, unknown
