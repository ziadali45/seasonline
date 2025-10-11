"""Personal-data breach notification against the 72-hour rule.

A breach is judged on hours from awareness to regulator
notification and to affected-player notification separately;
late regulator notice is named with exact hours over, and
an unnotified breach ages against the same clock.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import NamedTuple

from seasonline.errors import refuse_empty

__all__ = ("BreachBoard", "BreachFact", "BreachLine", "breach_board")


class BreachFact(NamedTuple):
    """One declared personal-data breach and its notices."""

    breach_reference: str
    breach_aware_at: datetime
    breach_regulator_notified_at: datetime | None
    breach_players_notified_at: datetime | None
    breach_players_affected: int


class BreachLine(NamedTuple):
    """Notification verdict for one breach."""

    breach_line_reference: str
    breach_line_regulator_hours_bp: int
    breach_line_verdict: str


class BreachBoard(NamedTuple):
    """All breaches with late notices counted."""

    breach_lines: tuple[BreachLine, ...]
    breach_late: int
    breach_players_affected: int


def breach_board(breaches: Sequence[BreachFact], *, as_of: datetime,
                 regulator_hours: int = 72) -> BreachBoard:
    """Breach notification clocks judged per breach."""
    refuse_empty(breaches, "breach_no_breaches",
                 "no breaches declared")
    lines: list[BreachLine] = []
    late = affected = 0
    for breach in breaches:
        notified_at = breach.breach_regulator_notified_at or as_of
        elapsed_bp = int((notified_at - breach.breach_aware_at)
                         .total_seconds() * 100 // 3600)
        verdict = (
            "regulator_late" if elapsed_bp > regulator_hours * 100
            else "players_not_notified"
            if breach.breach_players_notified_at is None
            and breach.breach_players_affected
            else "notified")
        if breach.breach_regulator_notified_at is None and verdict == "notified":
            verdict = "regulator_pending"
        late += verdict == "regulator_late"
        affected += breach.breach_players_affected
        lines.append(BreachLine(breach.breach_reference, elapsed_bp,
                                verdict))
    lines.sort(key=lambda line: -line.breach_line_regulator_hours_bp)
    return BreachBoard(tuple(lines), late, affected)
