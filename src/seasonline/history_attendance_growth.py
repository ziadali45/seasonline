"""Historical attendance against capacity.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("GatehistoryBoard", "GatehistoryLine", "GatehistoryRow", "GatehistorySummary",
           "gatehistory_board", "gatehistory_summary")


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
    refuse_empty(rows, "gatehistory_no_rows", "no gatehistory rows declared")
    refuse_range(gatehistory_floor_bp, 0, 10000, "gatehistory_floor_range",
                 "gatehistory floor", " basis points")
    judged: list[GatehistoryLine] = []
    for row in rows:
        refuse_negative("gatehistory_count_negative",
                        f"gatehistory row {row.gatehistory_row_name!r}",
                        row.gatehistory_row_capacity, row.gatehistory_row_average_gate)
        gatehistory_rate = basis_points_of(row.gatehistory_row_average_gate,
                                        row.gatehistory_row_capacity)
        gatehistory_diff = (row.gatehistory_row_capacity
                         - row.gatehistory_row_average_gate)
        gatehistory_verdict = ("gatehistory_empty" if not row.gatehistory_row_capacity
                            else "gatehistory_thin" if gatehistory_rate < gatehistory_floor_bp
                            else "gatehistory_strong")
        judged.append(GatehistoryLine(row.gatehistory_row_name,
                                row.gatehistory_row_capacity,
                                row.gatehistory_row_average_gate, gatehistory_rate,
                                gatehistory_diff, gatehistory_verdict))
    gatehistory_binding_line = max(
        judged, key=lambda line: line.gatehistory_line_rate_bp)
    gatehistory_overall = basis_points_of(
        sum(row.gatehistory_row_average_gate for row in rows),
        sum(row.gatehistory_row_capacity for row in rows))
    return GatehistoryBoard(tuple(judged),
                       gatehistory_binding_line.gatehistory_line_name,
                       gatehistory_overall,
                       sum(line.gatehistory_line_spare for line in judged))


def gatehistory_summary(board: GatehistoryBoard) -> GatehistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    gatehistory_headline = ("gatehistory_summary_strong"
                         if board.gatehistory_overall_bp >= 7000
                         else "gatehistory_summary_watch")
    return GatehistorySummary(gatehistory_headline, board.gatehistory_binding,
                        board.gatehistory_overall_bp)
