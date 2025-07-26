"""Call-up release compliance for international windows.

Clubs must release called-up players by a declared deadline
before the window opens and receive them back after it closes.
The board judges each call-up against the club fixtures either
side: a fixture inside the release span loses the player, and a
late release is named with its exact shortfall in days.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _call_bad

__all__ = ("CallupBoard", "CallupFact", "CallupLine", "callup_board")


class CallupFact(NamedTuple):
    """One player called up for one window, with club fixtures."""

    call_player_id: int
    call_player_name: str
    call_club: str
    call_released_on: date | None
    call_returned_on: date | None
    call_club_fixtures: tuple[date, ...]


class CallupLine(NamedTuple):
    """Release verdict for one call-up."""

    call_line_player_id: int
    call_line_player_name: str
    call_line_club: str
    call_line_release_due_on: date
    call_line_release_late_days: int
    call_line_fixtures_missed: int
    call_line_verdict: str


class CallupBoard(NamedTuple):
    """All call-ups for one window with compliance counts."""

    call_board_lines: tuple[CallupLine, ...]
    call_board_compliant: int
    call_board_late: int
    call_board_unreleased: int
    call_board_fixtures_missed: int


def callup_board(callups: Sequence[CallupFact], *, window_starts_on: date,
                 window_ends_on: date, release_days_before: int = 3,
                 return_days_after: int = 1) -> CallupBoard:
    """Judge releases against the deadline and club fixtures."""
    refuse_empty(callups, "callup_none", "no call-ups supplied")
    _call_bad(window_ends_on < window_starts_on, "callup_window_inverted",
              "international window ends before it starts")
    _call_bad(release_days_before < 0 or return_days_after < 0,
              "callup_shoulder_negative", "release shoulders cannot be negative")
    due = window_starts_on - timedelta(days=release_days_before)
    back_by = window_ends_on + timedelta(days=return_days_after)
    lines: list[CallupLine] = []
    compliant = late = unreleased = missed_total = 0
    for call in callups:
        missed = sum(1 for day in call.call_club_fixtures
                     if due <= day <= back_by)
        missed_total += missed
        if call.call_released_on is None:
            verdict, late_days = "unreleased", 0
            unreleased += 1
        elif call.call_released_on > due:
            verdict = "late_release"
            late_days = (call.call_released_on - due).days
            late += 1
        elif call.call_returned_on is not None and call.call_returned_on > back_by:
            verdict = "late_return"
            late_days = (call.call_returned_on - back_by).days
            late += 1
        else:
            verdict, late_days = "compliant", 0
            compliant += 1
        lines.append(CallupLine(call.call_player_id, call.call_player_name,
                                call.call_club, due, late_days, missed, verdict))
    lines.sort(key=lambda line: (line.call_line_verdict == "compliant",
                                 line.call_line_player_id))
    return CallupBoard(tuple(lines), compliant, late, unreleased, missed_total)
