"""Cash reserve against monthly obligations.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("ReservecoverBoard", "ReservecoverLine", "ReservecoverRow", "ReservecoverSummary",
           "reservecover_board", "reservecover_summary")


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
    refuse_empty(rows, "reservecover_no_rows", "no reservecover rows declared")
    refuse_range(reservecover_floor_bp, 0, 10000, "reservecover_floor_range",
                 "reservecover floor", " basis points")
    judged: list[ReservecoverLine] = []
    for row in rows:
        refuse_negative("reservecover_count_negative",
                        f"reservecover row {row.reservecover_row_name!r}",
                        row.reservecover_row_obligation_cents, row.reservecover_row_reserved_cents)
        reservecover_rate = basis_points_of(row.reservecover_row_reserved_cents,
                                        row.reservecover_row_obligation_cents)
        reservecover_diff = (row.reservecover_row_obligation_cents
                         - row.reservecover_row_reserved_cents)
        reservecover_verdict = (
            "reservecover_empty" if not row.reservecover_row_obligation_cents
            else "reservecover_thin" if reservecover_rate < reservecover_floor_bp
            else "reservecover_buffered")
        judged.append(ReservecoverLine(row.reservecover_row_name,
                                row.reservecover_row_obligation_cents,
                                row.reservecover_row_reserved_cents, reservecover_rate,
                                reservecover_diff, reservecover_verdict))
    reservecover_binding_line = max(
        judged, key=lambda line: line.reservecover_line_gap_cents)
    reservecover_overall = basis_points_of(
        sum(row.reservecover_row_reserved_cents for row in rows),
        sum(row.reservecover_row_obligation_cents for row in rows))
    return ReservecoverBoard(tuple(judged),
                       reservecover_binding_line.reservecover_line_name,
                       reservecover_overall,
                       sum(line.reservecover_line_gap_cents for line in judged))


def reservecover_summary(board: ReservecoverBoard) -> ReservecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    reservecover_headline = ("reservecover_summary_strong"
                         if board.reservecover_overall_bp >= 9000
                         else "reservecover_summary_watch")
    return ReservecoverSummary(reservecover_headline, board.reservecover_binding,
                        board.reservecover_overall_bp)
