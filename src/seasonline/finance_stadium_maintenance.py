"""Stadium maintenance cover against plan.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MaintenancecoverBoard", "MaintenancecoverLine", "MaintenancecoverRow",
           "MaintenancecoverSummary", "maintenancecover_board", "maintenancecover_summary")


class MaintenancecoverRow(NamedTuple):
    """Declared stadium maintenance cover against plan facts for one row."""

    maintenancecover_row_name: str
    maintenancecover_row_planned_cents: int
    maintenancecover_row_spent_cents: int


class MaintenancecoverLine(NamedTuple):
    """Judged stadium maintenance cover against plan line for one row."""

    maintenancecover_line_name: str
    maintenancecover_line_planned_cents: int
    maintenancecover_line_spent_cents: int
    maintenancecover_line_rate_bp: int
    maintenancecover_line_gap_cents: int
    maintenancecover_line_verdict: str


class MaintenancecoverBoard(NamedTuple):
    """All stadium maintenance cover against plan lines with the binding row named."""

    maintenancecover_lines: tuple[MaintenancecoverLine, ...]
    maintenancecover_binding: str
    maintenancecover_overall_bp: int
    maintenancecover_total_gap_cents: int


class MaintenancecoverSummary(NamedTuple):
    """Headline stadium maintenance cover against plan summary for operators."""

    maintenancecover_summary_verdict: str
    maintenancecover_summary_binding: str
    maintenancecover_summary_overall_bp: int


def maintenancecover_board(rows: Sequence[MaintenancecoverRow], *,
                   maintenancecover_floor_bp: int = 8500) -> MaintenancecoverBoard:
    """Judge stadium maintenance cover against plan row by row against the floor."""
    maintenancecover_judged = judge_board(
        tuple((row.maintenancecover_row_name, row.maintenancecover_row_planned_cents,
               row.maintenancecover_row_spent_cents) for row in rows),
        floor_bp=maintenancecover_floor_bp,
        verdicts=("maintenancecover_deferred", "maintenancecover_partial",
                  "maintenancecover_maintained"),
        prefix="maintenancecover")
    return MaintenancecoverBoard(
        tuple(MaintenancecoverLine(*line) for line in maintenancecover_judged.judged_lines),
        maintenancecover_judged.judged_binding, maintenancecover_judged.judged_overall_bp,
        maintenancecover_judged.judged_total_diff)


def maintenancecover_summary(board: MaintenancecoverBoard, *,
                   maintenancecover_floor_bp: int = 8500) -> MaintenancecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MaintenancecoverSummary(
        summary_verdict("maintenancecover", board.maintenancecover_overall_bp,
                        maintenancecover_floor_bp),
        board.maintenancecover_binding, board.maintenancecover_overall_bp)
