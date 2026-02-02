"""Ticket yield against face value by stand.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TicketyieldBoard", "TicketyieldLine", "TicketyieldRow",
           "TicketyieldSummary", "ticketyield_board", "ticketyield_summary")


class TicketyieldRow(NamedTuple):
    """Declared ticket yield against face value by stand facts for one row."""

    ticketyield_row_name: str
    ticketyield_row_face_cents: int
    ticketyield_row_taken_cents: int


class TicketyieldLine(NamedTuple):
    """Judged ticket yield against face value by stand line for one row."""

    ticketyield_line_name: str
    ticketyield_line_face_cents: int
    ticketyield_line_taken_cents: int
    ticketyield_line_rate_bp: int
    ticketyield_line_gap_cents: int
    ticketyield_line_verdict: str


class TicketyieldBoard(NamedTuple):
    """All ticket yield against face value by stand lines with the binding row named."""

    ticketyield_lines: tuple[TicketyieldLine, ...]
    ticketyield_binding: str
    ticketyield_overall_bp: int
    ticketyield_total_gap_cents: int


class TicketyieldSummary(NamedTuple):
    """Headline ticket yield against face value by stand summary for operators."""

    ticketyield_summary_verdict: str
    ticketyield_summary_binding: str
    ticketyield_summary_overall_bp: int


def ticketyield_board(rows: Sequence[TicketyieldRow], *,
                   ticketyield_floor_bp: int = 8000) -> TicketyieldBoard:
    """Judge ticket yield against face value by stand row by row against the floor."""
    ticketyield_judged = judge_board(
        tuple((row.ticketyield_row_name, row.ticketyield_row_face_cents,
               row.ticketyield_row_taken_cents) for row in rows),
        floor_bp=ticketyield_floor_bp,
        verdicts=("ticketyield_empty", "ticketyield_discounted", "ticketyield_full"),
        prefix="ticketyield")
    return TicketyieldBoard(
        tuple(TicketyieldLine(*line) for line in ticketyield_judged.judged_lines),
        ticketyield_judged.judged_binding, ticketyield_judged.judged_overall_bp,
        ticketyield_judged.judged_total_diff)


def ticketyield_summary(board: TicketyieldBoard, *,
                   ticketyield_floor_bp: int = 8000) -> TicketyieldSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TicketyieldSummary(
        summary_verdict("ticketyield", board.ticketyield_overall_bp,
                        ticketyield_floor_bp),
        board.ticketyield_binding, board.ticketyield_overall_bp)
