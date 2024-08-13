"""Rest and displacement across a combined league-and-cup calendar.

Split from ``cup_planning``: rolling-window congestion stays
there, while the gap judgements -- rest violations spanning
competition boundaries, per-team rest summaries, and league
fixtures squeezed by cup weeks -- live here.  Pure functions over
the same fixture slots; ``cup_planning`` re-exports these names
lazily for its existing callers.
"""

from collections.abc import Sequence
from datetime import date
from itertools import pairwise
from typing import NamedTuple

from seasonline.cup_planning import CupFixtureSlot, _checked_slots
from seasonline.errors import refuse_input_if as _cup_bad
from seasonline.money import basis_points_of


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



def nearest_day(days: list[date], anchor: date) -> date:
    """The date nearest ``anchor``; ties break to the earlier date."""
    return min(days, key=lambda day: (abs((day - anchor).days), day))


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
        nearest = nearest_day(cup_dates, league_slot.slot_on)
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
