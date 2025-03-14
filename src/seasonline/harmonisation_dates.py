"""Harmonised dates: free slots, displacement and phase overlap.

Once clashes are known an operator needs somewhere to move a
fixture: dates clear of every competition and of the rest rule,
the knock-on a postponement creates in the other competition,
and whether division calendars overlap inside the season span.
Pure engines over the dated fixtures ``harmonisation`` checks.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _dates_bad
from seasonline.harmonisation import DatedFixture, checked_fixtures


class FreeDateLine(NamedTuple):
    """One candidate date clear of fixtures and the rest rule."""

    free_on: date
    free_weekday: str
    free_clearance_days: int
    free_nearest_on: date
    free_verdict: str


def free_date_lines(fixtures: Sequence[DatedFixture], *, from_on: date, to_on: date,
                    clubs: tuple[str, ...] = (), min_rest_days: int = 2,
                    limit: int = 10) -> tuple[FreeDateLine, ...]:
    """Candidate dates avoiding every competition and rest rule.

    A date is free when no judged club plays that day and the
    nearest fixture of those clubs is more than ``min_rest_days``
    away either side, the same gap the rest board calls a
    breach.  With no clubs named every club on the calendar is
    judged, so the date suits a rearranged tie between any two
    of them.  Rows rank widest clearance first, earliest on
    ties; an empty result is a real answer, not a refusal.
    """
    _dates_bad(to_on < from_on, "harm_free_span", "free-date range ends before it starts")
    _dates_bad((to_on - from_on).days > 366, "harm_free_span",
               "free-date range must lie within 367 days")
    _dates_bad(not 0 <= min_rest_days <= 14, "harm_free_rest",
               "free-date minimum rest must lie in 0..14 days")
    _dates_bad(not 1 <= limit <= 60, "harm_free_limit", "free-date limit must lie in 1..60")
    _dates_bad(any(not club.strip() for club in clubs)
               or len(set(clubs)) != len(clubs), "harm_free_clubs",
               "free-date clubs must be named once each")
    free_ordered = checked_fixtures(fixtures)
    free_known = {club for row in free_ordered
                  for club in (row.harm_home_club, row.harm_away_club)}
    _dates_bad(any(club not in free_known for club in clubs), "harm_free_club_unknown",
               "free-date club is not on the judged calendar")
    free_days = sorted({row.harm_on for row in free_ordered if not clubs or any(
        club in (row.harm_home_club, row.harm_away_club) for club in clubs)})
    free_found: list[FreeDateLine] = []
    free_cursor = from_on
    while free_cursor <= to_on:
        free_nearest = min(free_days, key=lambda day: (abs((day - free_cursor).days), day))
        free_clearance = abs((free_nearest - free_cursor).days)
        if free_clearance > min_rest_days:
            free_found.append(FreeDateLine(free_on=free_cursor,
                free_weekday=free_cursor.strftime("%A"), free_clearance_days=free_clearance,
                free_nearest_on=free_nearest,
                free_verdict="wide" if free_clearance > min_rest_days + 3 else "clear"))
        free_cursor += timedelta(days=1)
    return tuple(sorted(free_found, key=lambda row: (-row.free_clearance_days, row.free_on))
                 [:limit])


class PostponementDisplacementLine(NamedTuple):
    """One postponed fixture and its cross-competition knock-on."""

    displaced_fixture_id: int
    displaced_competition: str
    displaced_originally_on: date
    displaced_scheduled_on: date
    displaced_delay_days: int
    displaced_knock_on: int
    displaced_nearest_gap_days: int | None
    displaced_verdict: str


def displacement_lines(postponed: Sequence[tuple[DatedFixture, date]],
                       fixtures: Sequence[DatedFixture], *,
                       min_gap_days: int = 3) -> tuple[PostponementDisplacementLine, ...]:
    """Postponement displacement across competitions.

    Each postponed fixture carries the date it was moved from;
    its new date is judged against the other competitions'
    fixtures for both clubs.  A same-day fixture in another
    competition is ``clashing``, one inside ``min_gap_days`` is
    ``squeezed``, and a clean landing is ``clear`` however long
    the delay.  Moving a fixture earlier than its original
    date is not a postponement and refuses.
    """
    _dates_bad(not 0 <= min_gap_days <= 30, "harm_displaced_gap",
               "displacement minimum gap must lie in 0..30 days")
    _dates_bad(not postponed, "harm_displaced_empty",
               "at least one postponed fixture is required")
    displaced_calendar = checked_fixtures(fixtures)
    displaced_found: list[PostponementDisplacementLine] = []
    for displaced_row, displaced_originally in postponed:
        _dates_bad(displaced_row.harm_on < displaced_originally, "harm_displaced_earlier",
                   "postponed fixture is scheduled before its original date")
        displaced_others = [row for row in displaced_calendar
                            if row.harm_fixture_id != displaced_row.harm_fixture_id
                            and row.harm_competition != displaced_row.harm_competition
                            and {row.harm_home_club, row.harm_away_club}
                            & {displaced_row.harm_home_club, displaced_row.harm_away_club}]
        displaced_gaps = [abs((row.harm_on - displaced_row.harm_on).days)
                          for row in displaced_others]
        displaced_knock_on = sum(1 for gap in displaced_gaps if gap < min_gap_days)
        displaced_verdict = ("clashing" if displaced_gaps and min(displaced_gaps) == 0
                             else "squeezed" if displaced_knock_on else "clear")
        displaced_found.append(PostponementDisplacementLine(
            displaced_fixture_id=displaced_row.harm_fixture_id,
            displaced_competition=displaced_row.harm_competition,
            displaced_originally_on=displaced_originally,
            displaced_scheduled_on=displaced_row.harm_on,
            displaced_delay_days=(displaced_row.harm_on - displaced_originally).days,
            displaced_knock_on=displaced_knock_on,
            displaced_nearest_gap_days=min(displaced_gaps) if displaced_gaps else None,
            displaced_verdict=displaced_verdict))
    displaced_rank = {"clashing": 0, "squeezed": 1, "clear": 2}
    return tuple(sorted(displaced_found, key=lambda row: (displaced_rank[row.displaced_verdict],
                                                          -row.displaced_delay_days,
                                                          row.displaced_fixture_id)))


class PhaseLine(NamedTuple):
    """One competition's span inside the season calendar."""

    phase_competition: str
    phase_fixtures: int
    phase_first_on: date
    phase_last_on: date
    phase_span_days: int
    phase_outside_window: int
    phase_max_overlap_days: int
    phase_overlaps_with: str | None
    phase_verdict: str


def phase_lines(fixtures: Sequence[DatedFixture], *, season_starts_on: date,
                season_ends_on: date) -> tuple[PhaseLine, ...]:
    """Season span and phase overlap audit by competition.

    A competition running outside the season window is a
    calendar fault however tidy its own dates are, so it
    verdicts ``outside_window`` first; overlapping another
    competition's span is normal for league beside cup and
    verdicts ``overlapping`` with the widest overlap named,
    while a competition sequenced clear of every other is
    ``sequential``.  Rows sort outside first, then widest
    overlap, then competition.
    """
    _dates_bad(season_ends_on < season_starts_on, "harm_phase_window",
               "season window ends before it starts")
    phase_by_competition: dict[str, list[DatedFixture]] = {}
    for phase_row in checked_fixtures(fixtures):
        phase_by_competition.setdefault(phase_row.harm_competition, []).append(phase_row)
    phase_spans = {name: (rows[0].harm_on, rows[-1].harm_on)
                   for name, rows in phase_by_competition.items()}
    phase_found: list[PhaseLine] = []
    for phase_name, phase_rows in phase_by_competition.items():
        phase_first, phase_last = phase_spans[phase_name]
        phase_overlaps = {other: max(0, (min(phase_last, span[1])
                                         - max(phase_first, span[0])).days + 1)
                          for other, span in phase_spans.items() if other != phase_name}
        phase_widest = max(phase_overlaps, key=lambda other: phase_overlaps[other],
                           default=None)
        phase_outside = sum(1 for row in phase_rows
                            if not season_starts_on <= row.harm_on <= season_ends_on)
        phase_verdict = ("outside_window" if phase_outside
                         else "overlapping" if phase_widest is not None
                         and phase_overlaps[phase_widest] > 0 else "sequential")
        phase_found.append(PhaseLine(phase_competition=phase_name,
            phase_fixtures=len(phase_rows), phase_first_on=phase_first,
            phase_last_on=phase_last, phase_span_days=(phase_last - phase_first).days + 1,
            phase_outside_window=phase_outside,
            phase_max_overlap_days=phase_overlaps[phase_widest] if phase_widest else 0,
            phase_overlaps_with=phase_widest if phase_widest is not None
            and phase_overlaps[phase_widest] > 0 else None, phase_verdict=phase_verdict))
    phase_rank = {"outside_window": 0, "overlapping": 1, "sequential": 2}
    return tuple(sorted(phase_found, key=lambda row: (phase_rank[row.phase_verdict],
                                                      -row.phase_max_overlap_days,
                                                      row.phase_competition)))
