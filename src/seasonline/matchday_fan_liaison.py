"""Fan liaison officer cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("FanliaisonBoard", "FanliaisonLine", "FanliaisonRow",
           "FanliaisonSummary", "fanliaison_board", "fanliaison_summary")


class FanliaisonRow(NamedTuple):
    """Declared fan liaison officer cover against plan facts for one row."""

    fanliaison_row_name: str
    fanliaison_row_planned_officers: int
    fanliaison_row_deployed_officers: int


class FanliaisonLine(NamedTuple):
    """Judged fan liaison officer cover against plan line for one row."""

    fanliaison_line_name: str
    fanliaison_line_planned_officers: int
    fanliaison_line_deployed_officers: int
    fanliaison_line_rate_bp: int
    fanliaison_line_variance: int
    fanliaison_line_verdict: str


class FanliaisonBoard(NamedTuple):
    """All fan liaison officer cover against plan lines with the binding row named."""

    fanliaison_lines: tuple[FanliaisonLine, ...]
    fanliaison_binding: str
    fanliaison_overall_bp: int
    fanliaison_total_variance: int


class FanliaisonSummary(NamedTuple):
    """Headline fan liaison officer cover against plan summary for operators."""

    fanliaison_summary_verdict: str
    fanliaison_summary_binding: str
    fanliaison_summary_overall_bp: int


def fanliaison_board(rows: Sequence[FanliaisonRow], *,
                   fanliaison_floor_bp: int = 10000) -> FanliaisonBoard:
    """Judge fan liaison officer cover against plan row by row against the floor."""
    fanliaison_judged = judge_board(
        tuple((row.fanliaison_row_name, row.fanliaison_row_planned_officers,
               row.fanliaison_row_deployed_officers) for row in rows),
        floor_bp=fanliaison_floor_bp,
        verdicts=("fanliaison_absent", "fanliaison_thin", "fanliaison_ready"),
        prefix="fanliaison", against_plan=True)
    return FanliaisonBoard(
        tuple(FanliaisonLine(*line) for line in fanliaison_judged.judged_lines),
        fanliaison_judged.judged_binding, fanliaison_judged.judged_overall_bp,
        fanliaison_judged.judged_total_diff)


def fanliaison_summary(board: FanliaisonBoard, *,
                   fanliaison_floor_bp: int = 10000) -> FanliaisonSummary:
    """Headline verdict: overall rate against the declared floor."""
    return FanliaisonSummary(
        summary_verdict("fanliaison", board.fanliaison_overall_bp,
                        fanliaison_floor_bp),
        board.fanliaison_binding, board.fanliaison_overall_bp)
