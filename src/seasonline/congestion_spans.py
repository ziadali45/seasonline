"""Calendar span, weekday and month load across competitions.

Split from ``congestion_calendar`` at the span seam: weekly
boards judge load per club-week; these lines judge how the
whole calendar is shaped -- competition transitions, club
spans, weekdays and months.  Pure functions over
``CupFixtureSlot`` values; malformed input refuses.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.cup_planning import CupFixtureSlot, _checked_slots
from seasonline.errors import refuse_input_if as _load_bad
from seasonline.money import basis_points_of


class CompetitionPairLine(NamedTuple):
    """Rest gaps between one ordered pair of competitions."""

    pair_from_competition: str
    pair_to_competition: str
    pair_gaps: int
    pair_minimum_gap_days: int
    pair_mean_gap_basis_points: int
    pair_breaches: int
    pair_verdict: str


def competition_pair_lines(slots: Sequence[CupFixtureSlot], *, min_rest_days: int = 2
                           ) -> tuple[CompetitionPairLine, ...]:
    """Which competition transitions squeeze clubs hardest.

    Consecutive fixtures per club form ordered competition
    pairs (league to cup, cup to league, league to league);
    each pair's gaps are judged together.  Mean gap is basis
    points of a week.  The verdict is ``squeezed`` when any gap
    breaches the rest minimum, ``tight`` when the minimum gap
    sits within a day above it, and ``clear`` otherwise.  Rows
    sort most breaches first, then smallest mean gap.
    """
    from itertools import pairwise

    _load_bad(not 0 <= min_rest_days <= 14, "load_pair_minimum",
              "minimum rest must lie in 0..14 days")
    pair_ordered = _checked_slots(slots)
    pair_gaps: dict[tuple[str, str], list[int]] = {}
    for pair_earlier, pair_later in pairwise(pair_ordered):
        if pair_earlier.slot_team_id != pair_later.slot_team_id:
            continue  # sorted by club first; pairs never span clubs
        pair_key = (pair_earlier.slot_competition, pair_later.slot_competition)
        pair_gaps.setdefault(pair_key, []).append((pair_later.slot_on - pair_earlier.slot_on).days)
    _load_bad(not pair_gaps, "load_pair_empty", "at least one club needs two fixtures")
    pair_lines: list[CompetitionPairLine] = []
    for (pair_from, pair_to), pair_values in pair_gaps.items():
        pair_breaches = sum(1 for gap in pair_values
                            if gap <= min_rest_days)
        pair_minimum = min(pair_values)
        pair_verdict = ("squeezed" if pair_breaches
                        else "tight" if pair_minimum <= min_rest_days + 1
                        else "clear")
        pair_lines.append(CompetitionPairLine(
            pair_from_competition=pair_from, pair_to_competition=pair_to,
            pair_gaps=len(pair_values), pair_minimum_gap_days=pair_minimum,
            pair_mean_gap_basis_points=basis_points_of(sum(pair_values), len(pair_values) * 7),
            pair_breaches=pair_breaches, pair_verdict=pair_verdict))
    return tuple(sorted(pair_lines, key=lambda row: (
        -row.pair_breaches, row.pair_mean_gap_basis_points,
        row.pair_from_competition, row.pair_to_competition)))


class ClubSpanLine(NamedTuple):
    """Calendar span and fixture density for one club."""

    span_team_id: int
    span_first_on: date
    span_last_on: date
    span_days: int
    span_fixtures: int
    span_competitions: tuple[str, ...]
    span_density_basis_points: int
    span_longest_gap_days: int
    span_verdict: str


def club_span_lines(slots: Sequence[CupFixtureSlot]) -> tuple[ClubSpanLine, ...]:
    """How compressed each club's whole calendar span is.

    Density is fixtures per week over the span from first to
    last fixture inclusive, in basis points of three fixtures
    a week.  The verdict is ``compressed`` at two-thirds of
    that density or more, ``spread`` under one third, and
    ``balanced`` between, so a club crammed into a short window
    reads apart from one stretched over a season.  A single
    fixture spans one day.  Rows sort densest first, then club.
    """
    from itertools import pairwise

    span_ordered = _checked_slots(slots)
    span_lines: list[ClubSpanLine] = []
    for span_team_id in sorted({slot.slot_team_id for slot in span_ordered}):
        span_mine = [slot for slot in span_ordered
                     if slot.slot_team_id == span_team_id]
        span_first = min(slot.slot_on for slot in span_mine)
        span_last = max(slot.slot_on for slot in span_mine)
        span_days = (span_last - span_first).days + 1
        span_density = basis_points_of(len(span_mine) * 7, span_days * 3)
        span_gaps = [(later.slot_on - earlier.slot_on).days
                     for earlier, later in pairwise(span_mine)]
        span_verdict = ("compressed" if span_density >= 6_666
                        else "spread" if span_density < 3_333
                        else "balanced")
        span_lines.append(ClubSpanLine(span_team_id=span_team_id, span_first_on=span_first,
            span_last_on=span_last, span_days=span_days, span_fixtures=len(span_mine),
            span_competitions=tuple(sorted({slot.slot_competition for slot in span_mine})),
            span_density_basis_points=span_density, span_longest_gap_days=max(span_gaps, default=0),
            span_verdict=span_verdict))
    return tuple(sorted(span_lines, key=lambda row: (
        -row.span_density_basis_points, row.span_team_id)))


class WeekdayLoadLine(NamedTuple):
    """Fixture load falling on one weekday."""

    weekday_name: str
    weekday_fixtures: int
    weekday_clubs: int
    weekday_competitions: tuple[str, ...]
    weekday_share_basis_points: int
    weekday_verdict: str


def weekday_load_lines(slots: Sequence[CupFixtureSlot]) -> tuple[WeekdayLoadLine, ...]:
    """Which weekdays carry the combined calendar.

    Share is basis points of every judged fixture.  The
    verdict is ``peak`` over a third of fixtures, ``quiet``
    under a tenth, and ``standard`` between, so a calendar
    stacked on Saturdays reads apart from one spread across
    the week.  Only weekdays holding fixtures appear; an
    empty weekday is absence, not a zero line.  Rows sort
    largest share first, then weekday order Monday to Sunday.
    """
    weekday_ordered = _checked_slots(slots)
    weekday_names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    weekday_lines: list[WeekdayLoadLine] = []
    for weekday_index, weekday_name in enumerate(weekday_names):
        weekday_mine = [slot for slot in weekday_ordered
                        if slot.slot_on.weekday() == weekday_index]
        if not weekday_mine:
            continue  # no fixtures that weekday: no line to judge
        weekday_share = basis_points_of(len(weekday_mine), len(weekday_ordered))
        weekday_verdict = ("peak" if weekday_share > 3_333
                           else "quiet" if weekday_share < 1_000
                           else "standard")
        weekday_lines.append(WeekdayLoadLine(weekday_name=weekday_name,
            weekday_fixtures=len(weekday_mine), weekday_clubs=len({slot.slot_team_id
                               for slot in weekday_mine}), weekday_competitions=tuple(sorted(
                {slot.slot_competition for slot in weekday_mine})),
            weekday_share_basis_points=weekday_share, weekday_verdict=weekday_verdict))
    return tuple(sorted(weekday_lines, key=lambda row: (-row.weekday_share_basis_points,
        weekday_names.index(row.weekday_name))))


class MonthLoadLine(NamedTuple):
    """Fixture load falling in one calendar month."""

    monthload_start: date
    monthload_fixtures: int
    monthload_clubs: int
    monthload_competitions: tuple[str, ...]
    monthload_share_basis_points: int
    monthload_busiest_club_fixtures: int
    monthload_verdict: str


def month_load_lines(slots: Sequence[CupFixtureSlot]
                     ) -> tuple[MonthLoadLine, ...]:
    """Which months carry the combined calendar.

    Share is basis points of every judged fixture.  The
    verdict is ``peak`` over a third of fixtures, ``quiet``
    under a tenth, and ``standard`` between.  The busiest
    club count names the worst single-club month inside the
    total, so a month heavy only because many clubs play
    reads apart from a month crushing one club.  Rows sort
    chronologically; a calendar reads in time order.
    """
    monthload_ordered = _checked_slots(slots)
    monthload_months = sorted({date(slot.slot_on.year, slot.slot_on.month, 1)
                               for slot in monthload_ordered})
    monthload_lines: list[MonthLoadLine] = []
    for monthload_start in monthload_months:
        monthload_mine = [slot for slot in monthload_ordered
                          if slot.slot_on.year == monthload_start.year
                          and slot.slot_on.month == monthload_start.month]
        monthload_share = basis_points_of(len(monthload_mine),
                                          len(monthload_ordered))
        monthload_verdict = ("peak" if monthload_share > 3_333
                             else "quiet" if monthload_share < 1_000
                             else "standard")
        monthload_per_club = [
            sum(1 for slot in monthload_mine
                if slot.slot_team_id == monthload_team_id)
            for monthload_team_id in
            {slot.slot_team_id for slot in monthload_mine}]
        monthload_lines.append(MonthLoadLine(
            monthload_start=monthload_start,
            monthload_fixtures=len(monthload_mine),
            monthload_clubs=len({slot.slot_team_id
                                 for slot in monthload_mine}),
            monthload_competitions=tuple(sorted(
                {slot.slot_competition for slot in monthload_mine})),
            monthload_share_basis_points=monthload_share,
            monthload_busiest_club_fixtures=max(monthload_per_club),
            monthload_verdict=monthload_verdict))
    return tuple(monthload_lines)
