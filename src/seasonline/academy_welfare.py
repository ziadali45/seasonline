"""Academy player welfare checks: host families and reviews.

Young players in host families need declared welfare checks
at a declared cadence; overdue checks are named per player
with days overdue, never averaged across the academy.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("WelfareBoard", "WelfareLine", "WelfarePlayer", "welfare_board")


class WelfarePlayer(NamedTuple):
    """One academy player: host family and last check."""

    welfare_player: str
    welfare_host_family: bool
    welfare_last_check_on: date | None


class WelfareLine(NamedTuple):
    """Welfare-check verdict for one player."""

    welfare_line_player: str
    welfare_line_days_since_check: int
    welfare_line_verdict: str


class WelfareBoard(NamedTuple):
    """All players with overdue count."""

    welfare_lines: tuple[WelfareLine, ...]
    welfare_overdue: int


def welfare_board(players: Sequence[WelfarePlayer], *, as_of: date,
                  max_gap_days: int = 42) -> WelfareBoard:
    """Welfare-check cadence per academy player."""
    refuse_empty(players, "welfare_no_players",
                 "no academy players declared")
    refuse_negative("welfare_gap_negative", "welfare gap", max_gap_days)
    lines: list[WelfareLine] = []
    overdue = 0
    for player in players:
        if player.welfare_last_check_on is None:
            days = -1
            verdict = "never_checked"
        else:
            days = (as_of - player.welfare_last_check_on).days
            verdict = ("overdue" if days > max_gap_days else "current")
        if not player.welfare_host_family and verdict == "never_checked":
            verdict = "not_required"
        overdue += verdict in ("overdue", "never_checked")
        lines.append(WelfareLine(player.welfare_player, days, verdict))
    lines.sort(key=lambda line: -line.welfare_line_days_since_check)
    return WelfareBoard(tuple(lines), overdue)
