"""Finals gate throughput by entrance.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("GateflowBoard", "GateflowLine", "GateflowRow", "GateflowSummary",
           "gateflow_board", "gateflow_summary")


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
    refuse_empty(rows, "gateflow_no_rows", "no gateflow rows declared")
    refuse_range(gateflow_floor_bp, 0, 10000, "gateflow_floor_range",
                 "gateflow floor", " basis points")
    judged: list[GateflowLine] = []
    for row in rows:
        refuse_negative("gateflow_count_negative",
                        f"gateflow row {row.gateflow_row_name!r}",
                        row.gateflow_row_capacity, row.gateflow_row_admitted)
        gateflow_rate = basis_points_of(row.gateflow_row_admitted,
                                        row.gateflow_row_capacity)
        gateflow_diff = row.gateflow_row_capacity - row.gateflow_row_admitted
        gateflow_verdict = ("gateflow_idle" if not row.gateflow_row_capacity
                            else "gateflow_tight" if gateflow_rate < gateflow_floor_bp
                            else "gateflow_flowing")
        judged.append(GateflowLine(row.gateflow_row_name,
                                row.gateflow_row_capacity,
                                row.gateflow_row_admitted, gateflow_rate,
                                gateflow_diff, gateflow_verdict))
    gateflow_binding_line = max(
        judged, key=lambda line: line.gateflow_line_rate_bp)
    gateflow_overall = basis_points_of(
        sum(row.gateflow_row_admitted for row in rows),
        sum(row.gateflow_row_capacity for row in rows))
    return GateflowBoard(tuple(judged),
                       gateflow_binding_line.gateflow_line_name,
                       gateflow_overall,
                       sum(line.gateflow_line_spare for line in judged))


def gateflow_summary(board: GateflowBoard) -> GateflowSummary:
    """Headline verdict: overall rate against the declared floor."""
    gateflow_headline = ("gateflow_summary_strong"
                         if board.gateflow_overall_bp >= 8500
                         else "gateflow_summary_watch")
    return GateflowSummary(gateflow_headline, board.gateflow_binding,
                        board.gateflow_overall_bp)
