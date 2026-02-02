"""Finals gate throughput by entrance.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GateflowBoard", "GateflowLine", "GateflowRow",
           "GateflowSummary", "gateflow_board", "gateflow_summary")


class GateflowRow(NamedTuple):
    """Declared finals gate throughput by entrance facts for one row."""

    gateflow_row_name: str
    gateflow_row_capacity: int
    gateflow_row_admitted: int


class GateflowLine(NamedTuple):
    """Judged finals gate throughput by entrance line for one row."""

    gateflow_line_name: str
    gateflow_line_capacity: int
    gateflow_line_admitted: int
    gateflow_line_rate_bp: int
    gateflow_line_spare: int
    gateflow_line_verdict: str


class GateflowBoard(NamedTuple):
    """All finals gate throughput by entrance lines with the binding row named."""

    gateflow_lines: tuple[GateflowLine, ...]
    gateflow_binding: str
    gateflow_overall_bp: int
    gateflow_total_spare: int


class GateflowSummary(NamedTuple):
    """Headline finals gate throughput by entrance summary for operators."""

    gateflow_summary_verdict: str
    gateflow_summary_binding: str
    gateflow_summary_overall_bp: int


def gateflow_board(rows: Sequence[GateflowRow], *,
                   gateflow_floor_bp: int = 8500) -> GateflowBoard:
    """Judge finals gate throughput by entrance row by row against the floor."""
    gateflow_judged = judge_board(
        tuple((row.gateflow_row_name, row.gateflow_row_capacity,
               row.gateflow_row_admitted) for row in rows),
        floor_bp=gateflow_floor_bp,
        verdicts=("gateflow_idle", "gateflow_tight", "gateflow_flowing"),
        prefix="gateflow", binding_by_rate=True)
    return GateflowBoard(tuple(GateflowLine(*line) for line in gateflow_judged.judged_lines),
                       gateflow_judged.judged_binding, gateflow_judged.judged_overall_bp,
                       gateflow_judged.judged_total_diff)


def gateflow_summary(board: GateflowBoard, *,
                   gateflow_floor_bp: int = 8500) -> GateflowSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GateflowSummary(
        summary_verdict("gateflow", board.gateflow_overall_bp,
                        gateflow_floor_bp),
        board.gateflow_binding, board.gateflow_overall_bp)
