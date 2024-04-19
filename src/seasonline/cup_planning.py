"""Multi-competition planning engines: cup alongside league.

Pure functions over caller-supplied fixture slots.  A team playing a
league and a cup at once is judged on the combined calendar, never on
either competition alone: congestion counts every slot inside a
rolling window, rest violations span competition boundaries, and a
cup week displaces the league rounds it collides with.  Dates are
explicit, shares are basis points floored once, and malformed input
is a typed refusal rather than a silently repaired calendar.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _cup_bad
from seasonline.money import basis_points_of


class CupFixtureSlot(NamedTuple):
    """One dated fixture for one team in one named competition."""

    slot_team_id: int
    slot_competition: str
    slot_on: date


class CongestionLine(NamedTuple):
    """Combined-calendar load for one team over the judged slots."""

    congested_team_id: int
    congested_total: int
    congested_cup_total: int
    busiest_window_start: date
    busiest_window_count: int
    busiest_window_competitions: tuple[str, ...]
    windows_over_limit: int
    congestion_basis_points: int
    congestion_verdict: str


def _checked_slots(slots: Sequence[CupFixtureSlot]) -> tuple[CupFixtureSlot, ...]:
    """Slots in date order, refusing blanks and exact duplicates.

    The same team cannot play the same competition twice on one date;
    two competitions on one date is exactly the congestion this
    module exists to surface, so that shape stays legal.
    """
    _cup_bad(not slots, "cup_slots_empty", "at least one fixture slot is required")
    _cup_bad(any(slot.slot_team_id < 1 for slot in slots), "cup_slot_team",
             "fixture slot team id must be positive")
    _cup_bad(any(not slot.slot_competition.strip() for slot in slots),
             "cup_slot_competition", "fixture slot competition must be named")
    keys = [(slot.slot_team_id, slot.slot_competition, slot.slot_on) for slot in slots]
    _cup_bad(len(set(keys)) != len(keys), "cup_slot_duplicate",
             "a team plays one competition at most once per date")
    return tuple(sorted(slots, key=lambda slot: (slot.slot_team_id, slot.slot_on,
                                                 slot.slot_competition)))


def congestion_profile(slots: Sequence[CupFixtureSlot], *, window_days: int = 14,
                       max_fixtures: int = 4,
                       cup_competition: str = "cup") -> tuple[CongestionLine, ...]:
    """Busiest rolling window per team across every competition.

    A window is ``window_days`` consecutive dates starting on a
    fixture date; only fixture-anchored windows are judged, because
    sliding the start to a rest day can never add a fixture.  The
    verdict is ``overloaded`` when the busiest window beats
    ``max_fixtures``, ``at_limit`` when it exactly meets it, and
    ``clear`` below it.  ``congestion_basis_points`` is the busiest
    count as a share of the limit, so 10000bp is exactly at limit
    and anything above it is overload by that margin.
    """
    _cup_bad(not 1 <= window_days <= 62, "cup_window_days",
             "congestion window must lie in 1..62 days")
    _cup_bad(not 1 <= max_fixtures <= 31, "cup_window_limit",
             "window fixture limit must lie in 1..31")
    _cup_bad(not cup_competition.strip(), "cup_competition_blank",
             "cup competition name must be non-blank")
    ordered = _checked_slots(slots)
    lines: list[CongestionLine] = []
    team_ids = sorted({slot.slot_team_id for slot in ordered})
    for congested_id in team_ids:
        mine = [slot for slot in ordered if slot.slot_team_id == congested_id]
        best_start = mine[0].slot_on
        best_count = 0
        best_competitions: tuple[str, ...] = ()
        over_limit = 0
        for anchor in mine:
            horizon = anchor.slot_on + timedelta(days=window_days - 1)
            inside = [slot for slot in mine if anchor.slot_on <= slot.slot_on <= horizon]
            over_limit += 1 if len(inside) > max_fixtures else 0
            if len(inside) > best_count:
                best_start, best_count = anchor.slot_on, len(inside)
                best_competitions = tuple(sorted({slot.slot_competition
                                                  for slot in inside}))
        verdict = ("overloaded" if best_count > max_fixtures
                   else "at_limit" if best_count == max_fixtures else "clear")
        lines.append(CongestionLine(
            congested_team_id=congested_id, congested_total=len(mine),
            congested_cup_total=sum(1 for slot in mine
                                    if slot.slot_competition == cup_competition),
            busiest_window_start=best_start, busiest_window_count=best_count,
            busiest_window_competitions=best_competitions,
            windows_over_limit=over_limit,
            congestion_basis_points=basis_points_of(best_count, max_fixtures),
            congestion_verdict=verdict))
    return tuple(sorted(lines, key=lambda line: (-line.busiest_window_count,
                                                 line.congested_team_id)))


class RestViolation(NamedTuple):
    """One too-short gap between consecutive fixtures for a team."""

    rest_team_id: int
    rest_previous_on: date
    rest_previous_competition: str
    rest_next_on: date
    rest_next_competition: str
    rest_gap_days: int
    rest_shortfall_days: int
    rest_cross_competition: bool


class RestSummary(NamedTuple):
    """Rest position for one team across the combined calendar."""

    summary_team_id: int
    summary_fixtures: int
    summary_minimum_gap_days: int | None
    summary_violations: int
    summary_cross_competition_violations: int
    summary_worst_shortfall_days: int


def rest_violations(slots: Sequence[CupFixtureSlot], *,
                    min_rest_days: int = 2) -> tuple[RestViolation, ...]:
    """Consecutive-fixture gaps shorter than the rest minimum.

    The gap is whole dates between fixtures, so Saturday to Tuesday
    is three days with two clear rest dates between them; a gap is a
    violation when it does not exceed ``min_rest_days``, meaning the
    team gets fewer clear dates than the minimum demands.  Same-date
    fixtures in two competitions gap zero and always violate.
    Violations sort worst shortfall first, then team, then date, so
    the tightest turnaround is the first row an operator reads.
    """
    _cup_bad(not 0 <= min_rest_days <= 14, "cup_rest_minimum",
             "minimum rest must lie in 0..14 days")
    rest_ordered = _checked_slots(slots)
    rest_found: list[RestViolation] = []
    for earlier, later in pairwise(rest_ordered):
        if earlier.slot_team_id != later.slot_team_id:
            continue  # sorted by team first; a new team starts a new chain
        gap = (later.slot_on - earlier.slot_on).days
        if gap <= min_rest_days:
            rest_found.append(RestViolation(
                rest_team_id=earlier.slot_team_id,
                rest_previous_on=earlier.slot_on,
                rest_previous_competition=earlier.slot_competition,
                rest_next_on=later.slot_on,
                rest_next_competition=later.slot_competition,
                rest_gap_days=gap,
                rest_shortfall_days=min_rest_days + 1 - gap,
                rest_cross_competition=(
                    earlier.slot_competition != later.slot_competition)))
    return tuple(sorted(rest_found, key=lambda row: (-row.rest_shortfall_days,
                                                row.rest_team_id,
                                                row.rest_previous_on)))


def rest_summaries(slots: Sequence[CupFixtureSlot], *,
                   min_rest_days: int = 2) -> tuple[RestSummary, ...]:
    """Per-team rest roll-up: tightest gap and violation counts.

    A team with a single fixture has no gap to judge, so its minimum
    is ``None`` rather than a fabricated zero; zero would read as a
    same-day double-header that never happened.
    """
    violations = rest_violations(slots, min_rest_days=min_rest_days)
    summary_ordered = _checked_slots(slots)
    summaries: list[RestSummary] = []
    for summary_id in sorted({slot.slot_team_id for slot in summary_ordered}):
        mine = [slot for slot in summary_ordered if slot.slot_team_id == summary_id]
        gaps = [(later.slot_on - earlier.slot_on).days
                for earlier, later in pairwise(mine)]
        own = [row for row in violations if row.rest_team_id == summary_id]
        summaries.append(RestSummary(
            summary_team_id=summary_id, summary_fixtures=len(mine),
            summary_minimum_gap_days=min(gaps) if gaps else None,
            summary_violations=len(own),
            summary_cross_competition_violations=sum(
                1 for row in own if row.rest_cross_competition),
            summary_worst_shortfall_days=max(
                (row.rest_shortfall_days for row in own), default=0)))
    return tuple(sorted(summaries, key=lambda row: (-row.summary_violations,
                                                    row.summary_team_id)))


class DisplacementPair(NamedTuple):
    """One league fixture squeezed by one cup fixture for a team."""

    displaced_team_id: int
    displaced_league_on: date
    displaced_cup_on: date
    displaced_gap_days: int
    displaced_side: str


class DisplacementLine(NamedTuple):
    """Displacement roll-up for one team in a cup week plan."""

    displacement_team_id: int
    displacement_league_fixtures: int
    displacement_cup_fixtures: int
    displacement_squeezed: int
    displacement_share_basis_points: int
    displacement_verdict: str


def cup_displacement(slots: Sequence[CupFixtureSlot], *,
                     cup_competition: str = "cup",
                     league_competition: str = "league",
                     min_gap_days: int = 3) -> tuple[DisplacementPair, ...]:
    """League fixtures falling inside the cup buffer for their team.

    A league fixture is displaced when a cup fixture for the same
    team sits within ``min_gap_days`` dates either side of it; the
    pair names which side the cup tie falls on (``before``,
    ``after`` or ``same_day``) because moving the league game away
    from a cup tie already played is a different conversation from
    protecting a team before one.  Each squeezed league fixture
    pairs with its nearest cup tie only, so one cup week cannot
    inflate the count by naming every tie in the buffer.
    """
    _cup_bad(not 0 <= min_gap_days <= 14, "cup_displacement_gap",
             "displacement buffer must lie in 0..14 days")
    _cup_bad(cup_competition == league_competition, "cup_displacement_names",
             "cup and league competitions must differ")
    displacement_ordered = _checked_slots(slots)
    pairs: list[DisplacementPair] = []
    for league_slot in displacement_ordered:
        if league_slot.slot_competition != league_competition:
            continue  # only league fixtures can be displaced by the cup
        cup_dates = [slot.slot_on for slot in displacement_ordered
                     if slot.slot_team_id == league_slot.slot_team_id
                     and slot.slot_competition == cup_competition
                     and abs((slot.slot_on - league_slot.slot_on).days)
                     <= min_gap_days]
        if not cup_dates:
            continue  # no cup tie inside the buffer; fixture stands
        nearest = min(cup_dates,
                      key=lambda day: (abs((day - league_slot.slot_on).days), day))
        signed_gap = (nearest - league_slot.slot_on).days
        pairs.append(DisplacementPair(
            displaced_team_id=league_slot.slot_team_id,
            displaced_league_on=league_slot.slot_on,
            displaced_cup_on=nearest,
            displaced_gap_days=abs(signed_gap),
            displaced_side=("same_day" if signed_gap == 0
                            else "after" if signed_gap > 0 else "before")))
    return tuple(sorted(pairs, key=lambda row: (row.displaced_gap_days,
                                                row.displaced_team_id,
                                                row.displaced_league_on)))


def displacement_lines(slots: Sequence[CupFixtureSlot], *, min_gap_days: int = 3,
                       cup_competition: str = "cup", league_competition: str = "league",
                       ) -> tuple[DisplacementLine, ...]:
    """Per-team squeezed share of the league calendar.

    The share is squeezed league fixtures over all league fixtures
    for the team in basis points; a team with no league fixture in
    the judged slots reports zero share with a ``no_league`` verdict
    rather than dividing by an empty calendar.
    """
    pairs = cup_displacement(slots, cup_competition=cup_competition,
                             league_competition=league_competition,
                             min_gap_days=min_gap_days)
    line_ordered = _checked_slots(slots)
    lines: list[DisplacementLine] = []
    for line_team_id in sorted({slot.slot_team_id for slot in line_ordered}):
        league_total = sum(1 for slot in line_ordered
                           if (slot.slot_team_id, slot.slot_competition)
                           == (line_team_id, league_competition))
        cup_total = sum(1 for slot in line_ordered
                        if slot.slot_team_id == line_team_id
                        and slot.slot_competition == cup_competition)
        squeezed = sum(1 for pair in pairs
                       if pair.displaced_team_id == line_team_id)
        verdict = ("no_league" if league_total == 0
                   else "displaced" if squeezed else "clear")
        lines.append(DisplacementLine(
            displacement_team_id=line_team_id,
            displacement_league_fixtures=league_total,
            displacement_cup_fixtures=cup_total,
            displacement_squeezed=squeezed,
            displacement_share_basis_points=basis_points_of(squeezed,
                                                            league_total),
            displacement_verdict=verdict))
    return tuple(sorted(lines, key=lambda row: (-row.displacement_squeezed,
                                                row.displacement_team_id)))
