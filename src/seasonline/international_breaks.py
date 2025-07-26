"""International break windows against the domestic fixture list.

A break is a declared span during which domestic fixtures must
not be scheduled; players are released a declared number of days
before it opens and return a declared number after it closes.
The board names every fixture inside a break or inside the
release/return shoulders, because a match two days before a
break still loses its called-up players.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _break_bad

__all__ = ("BreakBoard", "BreakClash", "BreakFact", "BreakFixture",
           "break_board", "release_span")


class BreakFact(NamedTuple):
    """One declared international window, inclusive both ends."""

    break_name: str
    break_starts_on: date
    break_ends_on: date


class BreakFixture(NamedTuple):
    """One domestic fixture judged against the windows."""

    fixture_id: int
    fixture_on: date
    fixture_label: str


class BreakClash(NamedTuple):
    """One fixture colliding with a break or its shoulders."""

    clash_fixture_id: int
    clash_label: str
    clash_on: date
    clash_break_name: str
    clash_kind: str
    clash_days_from_break: int


class BreakBoard(NamedTuple):
    """Every clash, plus the clean-fixture count."""

    break_board_clashes: tuple[BreakClash, ...]
    break_board_fixtures: int
    break_board_clean: int
    break_board_inside_break: int
    break_board_in_shoulder: int


def release_span(window: BreakFact, *, release_days: int,
                 return_days: int) -> tuple[date, date]:
    """First release day and last return day around one window."""
    _break_bad(release_days < 0 or return_days < 0,
               "break_shoulder_negative",
               "release/return shoulders cannot be negative")
    _break_bad(window.break_ends_on < window.break_starts_on,
               "break_window_inverted",
               f"break {window.break_name!r} ends before it starts")
    return (window.break_starts_on - timedelta(days=release_days),
            window.break_ends_on + timedelta(days=return_days))


def break_board(fixtures: Sequence[BreakFixture],
                windows: Sequence[BreakFact], *, release_days: int = 2,
                return_days: int = 1) -> BreakBoard:
    """Clashes of domestic fixtures with breaks and shoulders."""
    refuse_empty(windows, "break_no_windows", "no international windows declared")
    spans = [(window, *release_span(window, release_days=release_days,
                                     return_days=return_days))
             for window in windows]
    ordered = sorted(spans, key=lambda item: item[0].break_starts_on)
    for earlier, later in pairwise(ordered):
        _break_bad(later[1] <= earlier[2], "break_windows_overlap",
                   f"breaks {earlier[0].break_name!r} and "
                   f"{later[0].break_name!r} overlap with shoulders")
    clashes: list[BreakClash] = []
    inside = shoulder = 0
    clashed: set[int] = set()
    for fixture in fixtures:
        for window, span_start, span_end in ordered:
            if not span_start <= fixture.fixture_on <= span_end:
                continue
            clashed.add(fixture.fixture_id)
            if window.break_starts_on <= fixture.fixture_on <= window.break_ends_on:
                kind = "inside_break"
                inside += 1
                distance = 0
            elif fixture.fixture_on < window.break_starts_on:
                kind = "release_shoulder"
                shoulder += 1
                distance = (window.break_starts_on - fixture.fixture_on).days
            else:
                kind = "return_shoulder"
                shoulder += 1
                distance = (fixture.fixture_on - window.break_ends_on).days
            clashes.append(BreakClash(
                clash_fixture_id=fixture.fixture_id,
                clash_label=fixture.fixture_label, clash_on=fixture.fixture_on,
                clash_break_name=window.break_name, clash_kind=kind,
                clash_days_from_break=distance))
    clashes.sort(key=lambda clash: (clash.clash_on, clash.clash_fixture_id))
    return BreakBoard(break_board_clashes=tuple(clashes),
                      break_board_fixtures=len(fixtures),
                      break_board_clean=len(fixtures) - len(clashed),
                      break_board_inside_break=inside,
                      break_board_in_shoulder=shoulder)
