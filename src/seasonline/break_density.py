"""Playing-weekend density once international breaks are removed.

A season span looks roomy until break weekends, cup weekends
and declared blackout dates come out.  This board counts the
weekends that remain for league rounds and the rounds-per-
weekend pressure that creates, with every removed weekend
named by its reason.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _density_bad
from seasonline.money import basis_points_of

__all__ = ("DensityBoard", "DensityWeekend", "density_board")


class DensityWeekend(NamedTuple):
    """One Saturday-anchored weekend of the season span."""

    density_line_saturday: date
    density_line_reason: str


class DensityBoard(NamedTuple):
    """Weekend supply against the rounds that must fit."""

    density_board_weekends: tuple[DensityWeekend, ...]
    density_board_total_weekends: int
    density_board_available_weekends: int
    density_board_rounds: int
    density_board_rounds_per_weekend_bp: int
    density_board_spare_weekends: int
    density_board_verdict: str


def _saturdays(starts_on: date, ends_on: date) -> list[date]:
    first = starts_on + timedelta(days=(5 - starts_on.weekday()) % 7)
    days = []
    while first <= ends_on:
        days.append(first)
        first += timedelta(days=7)
    return days


def density_board(*, starts_on: date, ends_on: date, rounds: int,
                  break_spans: Sequence[tuple[date, date]] = (),
                  blackout_dates: Sequence[date] = (),
                  cup_weekends: Sequence[date] = ()) -> DensityBoard:
    """Weekends left for league rounds after every removal."""
    _density_bad(ends_on < starts_on, "density_span_inverted",
                 "season span ends before it starts")
    _density_bad(rounds <= 0, "density_rounds_not_positive",
                 "league rounds must be positive")
    for span_start, span_end in break_spans:
        _density_bad(span_end < span_start, "density_break_inverted",
                     "a break span ends before it starts")
    blackouts = set(blackout_dates)
    cups = {day - timedelta(days=(day.weekday() - 5) % 7)
            for day in cup_weekends}
    weekends: list[DensityWeekend] = []
    available = 0
    for saturday in _saturdays(starts_on, ends_on):
        sunday = saturday + timedelta(days=1)
        if any(saturday <= span_end and sunday >= span_start
               for span_start, span_end in break_spans):
            reason = "international_break"
        elif saturday in blackouts or sunday in blackouts:
            reason = "blackout"
        elif saturday in cups:
            reason = "cup_weekend"
        else:
            reason = "available"
            available += 1
        weekends.append(DensityWeekend(saturday, reason))
    refuse_empty(weekends, "density_no_weekends", "season span contains no weekend")
    spare = available - rounds
    verdict = ("overfull" if spare < 0
               else "exact_fit" if spare == 0 else "roomy")
    return DensityBoard(
        tuple(weekends), len(weekends), available, rounds,
        basis_points_of(rounds, available) if available else 0,
        spare, verdict)
