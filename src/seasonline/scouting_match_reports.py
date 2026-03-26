"""Scouting match report delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ScoutreportBoard", "ScoutreportLine", "ScoutreportRow",
           "ScoutreportSummary", "scoutreport_board", "scoutreport_summary")


class ScoutreportRow(NamedTuple):
    """Declared scouting match report delivery against plan facts for one row."""

    scoutreport_row_name: str
    scoutreport_row_planned_reports: int
    scoutreport_row_filed_reports: int


class ScoutreportLine(NamedTuple):
    """Judged scouting match report delivery against plan line for one row."""

    scoutreport_line_name: str
    scoutreport_line_planned_reports: int
    scoutreport_line_filed_reports: int
    scoutreport_line_rate_bp: int
    scoutreport_line_variance: int
    scoutreport_line_verdict: str


class ScoutreportBoard(NamedTuple):
    """All scouting match report delivery against plan lines with the binding row named."""

    scoutreport_lines: tuple[ScoutreportLine, ...]
    scoutreport_binding: str
    scoutreport_overall_bp: int
    scoutreport_total_variance: int


class ScoutreportSummary(NamedTuple):
    """Headline scouting match report delivery against plan summary for operators."""

    scoutreport_summary_verdict: str
    scoutreport_summary_binding: str
    scoutreport_summary_overall_bp: int


def scoutreport_board(rows: Sequence[ScoutreportRow], *,
                   scoutreport_floor_bp: int = 10000) -> ScoutreportBoard:
    """Judge scouting match report delivery against plan row by row against the floor."""
    scoutreport_judged = judge_board(
        tuple((row.scoutreport_row_name, row.scoutreport_row_planned_reports,
               row.scoutreport_row_filed_reports) for row in rows),
        floor_bp=scoutreport_floor_bp,
        verdicts=("scoutreport_missing", "scoutreport_partial", "scoutreport_filed"),
        prefix="scoutreport", against_plan=True)
    return ScoutreportBoard(
        tuple(ScoutreportLine(*line) for line in scoutreport_judged.judged_lines),
        scoutreport_judged.judged_binding, scoutreport_judged.judged_overall_bp,
        scoutreport_judged.judged_total_diff)


def scoutreport_summary(board: ScoutreportBoard, *,
                   scoutreport_floor_bp: int = 10000) -> ScoutreportSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ScoutreportSummary(
        summary_verdict("scoutreport", board.scoutreport_overall_bp,
                        scoutreport_floor_bp),
        board.scoutreport_binding, board.scoutreport_overall_bp)
