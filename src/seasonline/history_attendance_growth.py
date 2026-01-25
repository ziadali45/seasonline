"""Historical attendance against capacity.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GatehistoryBoard", "GatehistoryLine", "GatehistoryRow",
           "GatehistorySummary", "gatehistory_board", "gatehistory_summary")


class GatehistoryRow(NamedTuple):
    """Declared historical attendance against capacity facts for one row."""

    gatehistory_row_name: str
    gatehistory_row_capacity: int
    gatehistory_row_average_gate: int


class GatehistoryLine(NamedTuple):
    """Judged historical attendance against capacity line for one row."""

    gatehistory_line_name: str
    gatehistory_line_capacity: int
    gatehistory_line_average_gate: int
    gatehistory_line_rate_bp: int
    gatehistory_line_spare: int
    gatehistory_line_verdict: str


class GatehistoryBoard(NamedTuple):
    """All historical attendance against capacity lines with the binding row named."""

    gatehistory_lines: tuple[GatehistoryLine, ...]
    gatehistory_binding: str
    gatehistory_overall_bp: int
    gatehistory_total_spare: int


class GatehistorySummary(NamedTuple):
    """Headline historical attendance against capacity summary for operators."""

    gatehistory_summary_verdict: str
    gatehistory_summary_binding: str
    gatehistory_summary_overall_bp: int


def gatehistory_board(rows: Sequence[GatehistoryRow], *,
                   gatehistory_floor_bp: int = 7000) -> GatehistoryBoard:
    """Judge historical attendance against capacity row by row against the floor."""
    gatehistory_judged = judge_board(
        tuple((row.gatehistory_row_name, row.gatehistory_row_capacity,
               row.gatehistory_row_average_gate) for row in rows),
        floor_bp=gatehistory_floor_bp,
        verdicts=("gatehistory_empty", "gatehistory_thin", "gatehistory_strong"),
        prefix="gatehistory", binding_by_rate=True)
    return GatehistoryBoard(
        tuple(GatehistoryLine(*line) for line in gatehistory_judged.judged_lines),
        gatehistory_judged.judged_binding, gatehistory_judged.judged_overall_bp,
        gatehistory_judged.judged_total_diff)


def gatehistory_summary(board: GatehistoryBoard, *,
                   gatehistory_floor_bp: int = 7000) -> GatehistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    return GatehistorySummary(
        summary_verdict("gatehistory", board.gatehistory_overall_bp,
                        gatehistory_floor_bp),
        board.gatehistory_binding, board.gatehistory_overall_bp)
