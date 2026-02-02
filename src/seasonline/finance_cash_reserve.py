"""Cash reserve against monthly obligations.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ReservecoverBoard", "ReservecoverLine", "ReservecoverRow",
           "ReservecoverSummary", "reservecover_board", "reservecover_summary")


class ReservecoverRow(NamedTuple):
    """Declared cash reserve against monthly obligations facts for one row."""

    reservecover_row_name: str
    reservecover_row_obligation_cents: int
    reservecover_row_reserved_cents: int


class ReservecoverLine(NamedTuple):
    """Judged cash reserve against monthly obligations line for one row."""

    reservecover_line_name: str
    reservecover_line_obligation_cents: int
    reservecover_line_reserved_cents: int
    reservecover_line_rate_bp: int
    reservecover_line_gap_cents: int
    reservecover_line_verdict: str


class ReservecoverBoard(NamedTuple):
    """All cash reserve against monthly obligations lines with the binding row named."""

    reservecover_lines: tuple[ReservecoverLine, ...]
    reservecover_binding: str
    reservecover_overall_bp: int
    reservecover_total_gap_cents: int


class ReservecoverSummary(NamedTuple):
    """Headline cash reserve against monthly obligations summary for operators."""

    reservecover_summary_verdict: str
    reservecover_summary_binding: str
    reservecover_summary_overall_bp: int


def reservecover_board(rows: Sequence[ReservecoverRow], *,
                   reservecover_floor_bp: int = 9000) -> ReservecoverBoard:
    """Judge cash reserve against monthly obligations row by row against the floor."""
    reservecover_judged = judge_board(
        tuple((row.reservecover_row_name, row.reservecover_row_obligation_cents,
               row.reservecover_row_reserved_cents) for row in rows),
        floor_bp=reservecover_floor_bp,
        verdicts=("reservecover_empty", "reservecover_thin", "reservecover_buffered"),
        prefix="reservecover")
    return ReservecoverBoard(
        tuple(ReservecoverLine(*line) for line in reservecover_judged.judged_lines),
        reservecover_judged.judged_binding, reservecover_judged.judged_overall_bp,
        reservecover_judged.judged_total_diff)


def reservecover_summary(board: ReservecoverBoard, *,
                   reservecover_floor_bp: int = 9000) -> ReservecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ReservecoverSummary(
        summary_verdict("reservecover", board.reservecover_overall_bp,
                        reservecover_floor_bp),
        board.reservecover_binding, board.reservecover_overall_bp)
