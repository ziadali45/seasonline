"""Evacuation drill currency and timed performance.

Drills are judged on recency and on the declared clearance
time against the stand limit together: a fast drill two
seasons ago proves nothing about today's stewarding team.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("DrillBoard", "DrillFact", "DrillLine", "drill_board")


class DrillFact(NamedTuple):
    """One declared evacuation drill at one stand."""

    drill_stand: str
    drill_on: date
    drill_clearance_minutes_bp: int
    drill_limit_minutes: int


class DrillLine(NamedTuple):
    """Currency and performance verdict for one stand."""

    drill_line_stand: str
    drill_line_days_since: int
    drill_line_verdict: str


class DrillBoard(NamedTuple):
    """All stands with overdue and slow counts."""

    drill_lines: tuple[DrillLine, ...]
    drill_overdue: int
    drill_slow: int


def drill_board(drills: Sequence[DrillFact], *, as_of: date,
                max_age_days: int = 365) -> DrillBoard:
    """Latest drill per stand judged at an explicit date."""
    refuse_empty(drills, "drill_no_drills", "no evacuation drills declared")
    latest: dict[str, DrillFact] = {}
    for drill in drills:
        refuse_negative("drill_clearance_negative",
                        f"stand {drill.drill_stand!r}",
                        drill.drill_clearance_minutes_bp)
        current = latest.get(drill.drill_stand)
        if current is None or drill.drill_on > current.drill_on:
            latest[drill.drill_stand] = drill
    lines: list[DrillLine] = []
    overdue = slow = 0
    for stand in sorted(latest):
        drill = latest[stand]
        days_since = (as_of - drill.drill_on).days
        verdict = ("overdue" if days_since > max_age_days
                   else "slow_clearance"
                   if drill.drill_clearance_minutes_bp
                   > drill.drill_limit_minutes * 10000
                   else "current")
        overdue += verdict == "overdue"
        slow += verdict == "slow_clearance"
        lines.append(DrillLine(stand, days_since, verdict))
    return DrillBoard(tuple(lines), overdue, slow)
