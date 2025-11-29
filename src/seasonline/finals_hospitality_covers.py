"""Finals hospitality cover fill by lounge.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CoverfillBoard", "CoverfillLine", "CoverfillRow", "CoverfillSummary",
           "coverfill_board", "coverfill_summary")


class CoverfillRow(NamedTuple):
    """Declared finals hospitality cover fill by lounge facts for one row."""

    coverfill_row_name: str
    coverfill_row_covers: int
    coverfill_row_guests: int


class CoverfillLine(NamedTuple):
    """Judged finals hospitality cover fill by lounge line for one row."""

    coverfill_line_name: str
    coverfill_line_covers: int
    coverfill_line_guests: int
    coverfill_line_rate_bp: int
    coverfill_line_spare: int
    coverfill_line_verdict: str


class CoverfillBoard(NamedTuple):
    """All finals hospitality cover fill by lounge lines with the binding row named."""

    coverfill_lines: tuple[CoverfillLine, ...]
    coverfill_binding: str
    coverfill_overall_bp: int
    coverfill_total_spare: int


class CoverfillSummary(NamedTuple):
    """Headline finals hospitality cover fill by lounge summary for operators."""

    coverfill_summary_verdict: str
    coverfill_summary_binding: str
    coverfill_summary_overall_bp: int


def coverfill_board(rows: Sequence[CoverfillRow], *,
                   coverfill_floor_bp: int = 8000) -> CoverfillBoard:
    """Judge finals hospitality cover fill by lounge row by row against the floor."""
    refuse_empty(rows, "coverfill_no_rows", "no coverfill rows declared")
    refuse_range(coverfill_floor_bp, 0, 10000, "coverfill_floor_range",
                 "coverfill floor", " basis points")
    judged: list[CoverfillLine] = []
    for row in rows:
        refuse_negative("coverfill_count_negative",
                        f"coverfill row {row.coverfill_row_name!r}",
                        row.coverfill_row_covers, row.coverfill_row_guests)
        coverfill_rate = basis_points_of(row.coverfill_row_guests,
                                        row.coverfill_row_covers)
        coverfill_diff = row.coverfill_row_covers - row.coverfill_row_guests
        coverfill_verdict = ("coverfill_empty" if not row.coverfill_row_covers
                            else "coverfill_quiet" if coverfill_rate < coverfill_floor_bp
                            else "coverfill_full")
        judged.append(CoverfillLine(row.coverfill_row_name,
                                row.coverfill_row_covers,
                                row.coverfill_row_guests, coverfill_rate,
                                coverfill_diff, coverfill_verdict))
    coverfill_binding_line = max(
        judged, key=lambda line: line.coverfill_line_rate_bp)
    coverfill_overall = basis_points_of(
        sum(row.coverfill_row_guests for row in rows),
        sum(row.coverfill_row_covers for row in rows))
    return CoverfillBoard(tuple(judged),
                       coverfill_binding_line.coverfill_line_name,
                       coverfill_overall,
                       sum(line.coverfill_line_spare for line in judged))


def coverfill_summary(board: CoverfillBoard) -> CoverfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    coverfill_headline = ("coverfill_summary_strong"
                         if board.coverfill_overall_bp >= 8000
                         else "coverfill_summary_watch")
    return CoverfillSummary(coverfill_headline, board.coverfill_binding,
                        board.coverfill_overall_bp)
