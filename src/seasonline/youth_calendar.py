"""School and exam blackout windows for youth fixtures.

Pure functions over caller-supplied fixtures and blackout windows.
Youth fixtures must not land in exam weeks or school holidays the
league has declared blacked out; a buffer of clear days either
side can be demanded so a final the morning after exams end is
still caught.  Windows that overlap merge for the day count, but
a fixture inside two windows names both -- the operator fixing
the calendar needs every reason, not the first one found.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
from seasonline.errors import refuse_input_if as _blackout_bad
from seasonline.money import basis_points_of


class BlackoutWindow(NamedTuple):
    """One declared blackout span, inclusive at both ends."""

    window_name: str
    window_starts_on: date
    window_ends_on: date


class YouthFixture(NamedTuple):
    """One youth fixture judged against the blackout windows."""

    youth_fixture_id: int
    youth_division: str
    youth_on: date
    youth_home: str
    youth_away: str


class BlackoutLine(NamedTuple):
    """Blackout verdict for one fixture, windows named in order."""

    blackout_fixture_id: int
    blackout_on: date
    blackout_windows: tuple[str, ...]
    blackout_status: str


class BlackoutBoard(NamedTuple):
    """Every youth fixture judged, with merged blackout day count."""

    blackout_lines: tuple[BlackoutLine, ...]
    blackout_blocked: int
    blackout_clear: int
    blackout_clear_basis_points: int
    blackout_merged_days: int


def _merged_days(windows: Sequence[BlackoutWindow], buffer_days: int) -> int:
    """Distinct blacked-out dates once buffers and overlaps merge."""
    spans = sorted((window.window_starts_on - timedelta(days=buffer_days),
                    window.window_ends_on + timedelta(days=buffer_days))
                   for window in windows)
    merged_total = 0
    span_start, span_end = spans[0]
    for next_start, next_end in spans[1:]:
        if next_start > span_end + timedelta(days=1):
            merged_total += (span_end - span_start).days + 1
            span_start, span_end = next_start, next_end
        span_end = max(span_end, next_end)
    return merged_total + (span_end - span_start).days + 1


def blackout_board(fixtures: Sequence[YouthFixture],
                   windows: Sequence[BlackoutWindow], *,
                   buffer_days: int = 0) -> BlackoutBoard:
    """Judge youth fixtures against blackout windows plus buffer.

    A fixture is ``blocked`` when its date falls inside any window
    widened by ``buffer_days`` at both ends, ``clear`` otherwise.
    Lines keep fixture order as supplied so the board reads like
    the calendar it judges; window names keep declaration order.
    """
    _blackout_bad(not fixtures, "blackout_fixtures_empty",
                  "at least one youth fixture is required")
    _blackout_bad(not windows, "blackout_windows_empty",
                  "at least one blackout window is required")
    _blackout_bad(not 0 <= buffer_days <= 14, "blackout_buffer_days",
                  "blackout buffer must lie in 0..14 days")
    _blackout_bad(any(not window.window_name.strip() for window in windows),
                  "blackout_window_name", "blackout window name must be non-blank")
    _blackout_bad(any(window.window_ends_on < window.window_starts_on
                      for window in windows),
                  "blackout_window_span", "blackout window ends before it starts")
    window_names = [window.window_name for window in windows]
    _blackout_bad(len(set(window_names)) != len(window_names),
                  "blackout_window_duplicate", "a blackout window is named twice")
    _blackout_bad(any(fixture.youth_fixture_id < 1 for fixture in fixtures),
                  "blackout_fixture_id", "youth fixture id must be positive")
    _blackout_bad(any(not fixture.youth_division.strip()
                      or not fixture.youth_home.strip()
                      or not fixture.youth_away.strip() for fixture in fixtures),
                  "blackout_fixture_names",
                  "division and team names must be non-blank")
    fixture_ids = [fixture.youth_fixture_id for fixture in fixtures]
    _blackout_bad(len(set(fixture_ids)) != len(fixture_ids),
                  "blackout_fixture_duplicate", "a youth fixture appears once")
    buffer = timedelta(days=buffer_days)
    lines: list[BlackoutLine] = []
    for youth_fixture in fixtures:
        hit_windows = tuple(
            window.window_name for window in windows
            if window.window_starts_on - buffer <= youth_fixture.youth_on
            <= window.window_ends_on + buffer)
        lines.append(BlackoutLine(
            blackout_fixture_id=youth_fixture.youth_fixture_id,
            blackout_on=youth_fixture.youth_on,
            blackout_windows=hit_windows,
            blackout_status="blocked" if hit_windows else "clear"))
    blocked = verdict_count(lines, "blackout_status", "blocked")
    return BlackoutBoard(
        blackout_lines=tuple(lines), blackout_blocked=blocked,
        blackout_clear=len(lines) - blocked,
        blackout_clear_basis_points=basis_points_of(
            len(lines) - blocked, len(lines)),
        blackout_merged_days=_merged_days(windows, buffer_days))
