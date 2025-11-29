"""Finals broadcast compound space fit.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CompoundfitBoard", "CompoundfitLine", "CompoundfitRow", "CompoundfitSummary",
           "compoundfit_board", "compoundfit_summary")


class CompoundfitRow(NamedTuple):
    """Declared finals broadcast compound space fit facts for one row."""

    compoundfit_row_name: str
    compoundfit_row_slots: int
    compoundfit_row_occupied: int


class CompoundfitLine(NamedTuple):
    """Judged finals broadcast compound space fit line for one row."""

    compoundfit_line_name: str
    compoundfit_line_slots: int
    compoundfit_line_occupied: int
    compoundfit_line_rate_bp: int
    compoundfit_line_spare: int
    compoundfit_line_verdict: str


class CompoundfitBoard(NamedTuple):
    """All finals broadcast compound space fit lines with the binding row named."""

    compoundfit_lines: tuple[CompoundfitLine, ...]
    compoundfit_binding: str
    compoundfit_overall_bp: int
    compoundfit_total_spare: int


class CompoundfitSummary(NamedTuple):
    """Headline finals broadcast compound space fit summary for operators."""

    compoundfit_summary_verdict: str
    compoundfit_summary_binding: str
    compoundfit_summary_overall_bp: int


def compoundfit_board(rows: Sequence[CompoundfitRow], *,
                   compoundfit_floor_bp: int = 8500) -> CompoundfitBoard:
    """Judge finals broadcast compound space fit row by row against the floor."""
    refuse_empty(rows, "compoundfit_no_rows", "no compoundfit rows declared")
    refuse_range(compoundfit_floor_bp, 0, 10000, "compoundfit_floor_range",
                 "compoundfit floor", " basis points")
    judged: list[CompoundfitLine] = []
    for row in rows:
        refuse_negative("compoundfit_count_negative",
                        f"compoundfit row {row.compoundfit_row_name!r}",
                        row.compoundfit_row_slots, row.compoundfit_row_occupied)
        compoundfit_rate = basis_points_of(row.compoundfit_row_occupied,
                                        row.compoundfit_row_slots)
        compoundfit_diff = row.compoundfit_row_slots - row.compoundfit_row_occupied
        compoundfit_verdict = ("compoundfit_empty" if not row.compoundfit_row_slots
                            else "compoundfit_cramped" if compoundfit_rate < compoundfit_floor_bp
                            else "compoundfit_fitted")
        judged.append(CompoundfitLine(row.compoundfit_row_name,
                                row.compoundfit_row_slots,
                                row.compoundfit_row_occupied, compoundfit_rate,
                                compoundfit_diff, compoundfit_verdict))
    compoundfit_binding_line = max(
        judged, key=lambda line: line.compoundfit_line_rate_bp)
    compoundfit_overall = basis_points_of(
        sum(row.compoundfit_row_occupied for row in rows),
        sum(row.compoundfit_row_slots for row in rows))
    return CompoundfitBoard(tuple(judged),
                       compoundfit_binding_line.compoundfit_line_name,
                       compoundfit_overall,
                       sum(line.compoundfit_line_spare for line in judged))


def compoundfit_summary(board: CompoundfitBoard) -> CompoundfitSummary:
    """Headline verdict: overall rate against the declared floor."""
    compoundfit_headline = ("compoundfit_summary_strong"
                         if board.compoundfit_overall_bp >= 8500
                         else "compoundfit_summary_watch")
    return CompoundfitSummary(compoundfit_headline, board.compoundfit_binding,
                        board.compoundfit_overall_bp)
