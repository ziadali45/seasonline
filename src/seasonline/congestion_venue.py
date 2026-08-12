"""Venue load and postponement candidates over the combined calendar.

Split from the weekly-load calendar: a venue shared across
competitions and the fixtures worth moving when rest collapses are
judged here over the same slot facts, so the calendar module keeps
one subject -- load bucketed by week.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.congestion_calendar import weekly_load_board
from seasonline.cup_planning import CupFixtureSlot, _checked_slots, rest_violations
from seasonline.errors import refuse_input_if as _load_bad
from seasonline.errors import refuse_range


class VenueClashLine(NamedTuple):
    """One venue hosting fixtures from several competitions."""

    venue_name: str
    venue_fixtures: int
    venue_competitions: tuple[str, ...]
    venue_same_day: int
    venue_busiest_week: date
    venue_busiest_week_fixtures: int
    venue_verdict: str


def venue_clash_lines(fixtures: Sequence[tuple[str, str, date]], *,
        max_per_week: int = 4) -> tuple[VenueClashLine, ...]:
    """Venue load across competitions from (venue, competition, date).

    A venue shared by league and cup is judged on the combined
    calendar like a club: same-day counts dates hosting two-plus
    fixtures, the busiest Monday-start week is named, and the
    verdict is ``overloaded`` above ``max_per_week`` fixtures in
    that week, ``shared`` when competitions mix under it, and
    ``clear`` otherwise.  Exact duplicate fixtures refuse.
    """
    _load_bad(not fixtures, "venue_fixtures_empty", "at least one venue fixture is required")
    refuse_range(max_per_week, 1, 21, 'venue_week_cap', 'venue weekly cap')
    _load_bad(any(not venue.strip() or not competition.strip()
                  for venue, competition, _on in fixtures),
              "venue_fixture_blank", "venue and competition must be named")
    _load_bad(len(set(fixtures)) != len(fixtures), "venue_fixture_duplicate",
              "venue fixtures must be unique")
    venue_lines: list[VenueClashLine] = []
    for venue_name in sorted({fixture[0] for fixture in fixtures}):
        venue_mine = [fixture for fixture in fixtures
                      if fixture[0] == venue_name]
        venue_days = [fixture[2] for fixture in venue_mine]
        venue_weeks: dict[date, int] = {}
        for venue_day in venue_days:
            venue_monday = venue_day - timedelta(days=venue_day.weekday())
            venue_weeks[venue_monday] = venue_weeks.get(venue_monday, 0) + 1
        venue_busiest_week, venue_busiest = max(venue_weeks.items(),
            key=lambda item: (item[1], -item[0].toordinal()))
        venue_competitions = tuple(sorted({fixture[1] for fixture in venue_mine}))
        venue_verdict = ("overloaded" if venue_busiest > max_per_week
            else "shared" if len(venue_competitions) > 1 else "clear")
        venue_lines.append(VenueClashLine(venue_name=venue_name, venue_fixtures=len(venue_mine),
            venue_competitions=venue_competitions,
            venue_same_day=sum(1 for venue_day in set(venue_days)
                               if venue_days.count(venue_day) > 1),
            venue_busiest_week=venue_busiest_week, venue_busiest_week_fixtures=venue_busiest,
            venue_verdict=venue_verdict))
    venue_rank = {"overloaded": 0, "shared": 1, "clear": 2}
    return tuple(sorted(venue_lines, key=lambda row: (
        venue_rank[row.venue_verdict], -row.venue_fixtures, row.venue_name)))


class PostponementCandidate(NamedTuple):
    """One fixture whose move relieves the most congestion."""

    candidate_team_id: int
    candidate_competition: str
    candidate_on: date
    candidate_relief: int
    candidate_breaches_removed: int
    candidate_week_total: int


def postponement_candidates(slots: Sequence[CupFixtureSlot], *, min_rest_days: int = 2,
                            max_per_week: int = 3, cup_competition: str = "Cup",
                            playoff_competition: str = "Playoffs", limit: int = 5
                            ) -> tuple[PostponementCandidate, ...]:
    """Fixtures to move first, ranked by congestion relief.

    Relief is exact, not modelled: removing the fixture is
    re-judged, and relief counts rest breaches removed plus
    overloaded weeks removed, weighted as the risk score weights
    them (breach two, overloaded week four).  Only fixtures with
    positive relief are candidates; a clear calendar returns an
    empty tuple rather than naming fixtures to move for nothing.
    Ties break earliest date, then club, then competition.
    """
    from seasonline.cup_rest import rest_violations

    refuse_range(limit, 1, 50, 'load_candidate_limit', 'candidate limit')
    candidate_ordered = _checked_slots(slots)
    candidate_base_breaches = len(rest_violations(candidate_ordered, min_rest_days=min_rest_days))
    candidate_board = weekly_load_board(candidate_ordered, cup_competition=cup_competition,
        playoff_competition=playoff_competition, max_per_week=max_per_week)
    candidate_base_overloaded = sum(
        1 for row in candidate_board if row.load_verdict == "overloaded")
    candidate_week_totals = {(row.load_team_id, row.load_week_start): row.load_total
        for row in candidate_board}
    candidate_lines: list[PostponementCandidate] = []
    for candidate_slot in candidate_ordered:
        candidate_rest = tuple(slot for slot in candidate_ordered if slot != candidate_slot)
        if not candidate_rest:
            continue  # moving the only fixture relieves nothing
        candidate_breaches_removed = candidate_base_breaches - len(
            rest_violations(candidate_rest, min_rest_days=min_rest_days))
        candidate_overloaded_removed = candidate_base_overloaded - sum(
            1 for row in weekly_load_board(candidate_rest, cup_competition=cup_competition,
                playoff_competition=playoff_competition, max_per_week=max_per_week)
            if row.load_verdict == "overloaded")
        candidate_relief = (2 * candidate_breaches_removed
                            + 4 * candidate_overloaded_removed)
        if candidate_relief <= 0:
            continue
        candidate_monday = candidate_slot.slot_on - timedelta(
            days=candidate_slot.slot_on.weekday())
        candidate_lines.append(PostponementCandidate(candidate_team_id=candidate_slot.slot_team_id,
            candidate_competition=candidate_slot.slot_competition,
            candidate_on=candidate_slot.slot_on, candidate_relief=candidate_relief,
            candidate_breaches_removed=candidate_breaches_removed,
            candidate_week_total=candidate_week_totals[
                (candidate_slot.slot_team_id, candidate_monday)]))
    return tuple(sorted(candidate_lines, key=lambda row: (
        -row.candidate_relief, row.candidate_on, row.candidate_team_id,
        row.candidate_competition))[:limit])
