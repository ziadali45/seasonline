"""Ticket yield against face value by stand.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("TicketyieldBoard", "TicketyieldLine", "TicketyieldRow", "TicketyieldSummary",
           "ticketyield_board", "ticketyield_summary")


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
    refuse_empty(rows, "ticketyield_no_rows", "no ticketyield rows declared")
    refuse_range(ticketyield_floor_bp, 0, 10000, "ticketyield_floor_range",
                 "ticketyield floor", " basis points")
    judged: list[TicketyieldLine] = []
    for row in rows:
        refuse_negative("ticketyield_count_negative",
                        f"ticketyield row {row.ticketyield_row_name!r}",
                        row.ticketyield_row_face_cents, row.ticketyield_row_taken_cents)
        ticketyield_rate = basis_points_of(row.ticketyield_row_taken_cents,
                                        row.ticketyield_row_face_cents)
        ticketyield_diff = (row.ticketyield_row_face_cents
                         - row.ticketyield_row_taken_cents)
        ticketyield_verdict = (
            "ticketyield_empty" if not row.ticketyield_row_face_cents
            else "ticketyield_discounted" if ticketyield_rate < ticketyield_floor_bp
            else "ticketyield_full")
        judged.append(TicketyieldLine(row.ticketyield_row_name,
                                row.ticketyield_row_face_cents,
                                row.ticketyield_row_taken_cents, ticketyield_rate,
                                ticketyield_diff, ticketyield_verdict))
    ticketyield_binding_line = max(
        judged, key=lambda line: line.ticketyield_line_gap_cents)
    ticketyield_overall = basis_points_of(
        sum(row.ticketyield_row_taken_cents for row in rows),
        sum(row.ticketyield_row_face_cents for row in rows))
    return TicketyieldBoard(tuple(judged),
                       ticketyield_binding_line.ticketyield_line_name,
                       ticketyield_overall,
                       sum(line.ticketyield_line_gap_cents for line in judged))


def ticketyield_summary(board: TicketyieldBoard) -> TicketyieldSummary:
    """Headline verdict: overall rate against the declared floor."""
    ticketyield_headline = ("ticketyield_summary_strong"
                         if board.ticketyield_overall_bp >= 8000
                         else "ticketyield_summary_watch")
    return TicketyieldSummary(ticketyield_headline, board.ticketyield_binding,
                        board.ticketyield_overall_bp)
