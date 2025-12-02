"""Cup upset rate by round across seasons.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("UpsetrateBoard", "UpsetrateLine", "UpsetrateRow", "UpsetrateSummary",
           "upsetrate_board", "upsetrate_summary")


class UpsetrateRow(NamedTuple):
    """Declared cup upset rate by round across seasons facts for one row."""

    upsetrate_row_name: str
    upsetrate_row_ties: int
    upsetrate_row_upsets: int


class UpsetrateLine(NamedTuple):
    """Judged cup upset rate by round across seasons line for one row."""

    upsetrate_line_name: str
    upsetrate_line_ties: int
    upsetrate_line_upsets: int
    upsetrate_line_rate_bp: int
    upsetrate_line_failed: int
    upsetrate_line_verdict: str


class UpsetrateBoard(NamedTuple):
    """All cup upset rate by round across seasons lines with the binding row named."""

    upsetrate_lines: tuple[UpsetrateLine, ...]
    upsetrate_binding: str
    upsetrate_overall_bp: int
    upsetrate_total_failed: int


class UpsetrateSummary(NamedTuple):
    """Headline cup upset rate by round across seasons summary for operators."""

    upsetrate_summary_verdict: str
    upsetrate_summary_binding: str
    upsetrate_summary_overall_bp: int


def upsetrate_board(rows: Sequence[UpsetrateRow], *,
                   upsetrate_floor_bp: int = 2000) -> UpsetrateBoard:
    """Judge cup upset rate by round across seasons row by row against the floor."""
    refuse_empty(rows, "upsetrate_no_rows", "no upsetrate rows declared")
    refuse_range(upsetrate_floor_bp, 0, 10000, "upsetrate_floor_range",
                 "upsetrate floor", " basis points")
    judged: list[UpsetrateLine] = []
    for row in rows:
        refuse_negative("upsetrate_count_negative",
                        f"upsetrate row {row.upsetrate_row_name!r}",
                        row.upsetrate_row_ties, row.upsetrate_row_upsets)
        upsetrate_rate = basis_points_of(row.upsetrate_row_upsets,
                                        row.upsetrate_row_ties)
        upsetrate_diff = (row.upsetrate_row_ties
                         - row.upsetrate_row_upsets)
        upsetrate_verdict = ("upsetrate_none" if not row.upsetrate_row_ties
                            else "upsetrate_rare" if upsetrate_rate < upsetrate_floor_bp
                            else "upsetrate_volatile")
        judged.append(UpsetrateLine(row.upsetrate_row_name,
                                row.upsetrate_row_ties,
                                row.upsetrate_row_upsets, upsetrate_rate,
                                upsetrate_diff, upsetrate_verdict))
    upsetrate_binding_line = max(
        judged, key=lambda line: line.upsetrate_line_failed)
    upsetrate_overall = basis_points_of(
        sum(row.upsetrate_row_upsets for row in rows),
        sum(row.upsetrate_row_ties for row in rows))
    return UpsetrateBoard(tuple(judged),
                       upsetrate_binding_line.upsetrate_line_name,
                       upsetrate_overall,
                       sum(line.upsetrate_line_failed for line in judged))


def upsetrate_summary(board: UpsetrateBoard) -> UpsetrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    upsetrate_headline = ("upsetrate_summary_strong"
                         if board.upsetrate_overall_bp >= 2000
                         else "upsetrate_summary_watch")
    return UpsetrateSummary(upsetrate_headline, board.upsetrate_binding,
                        board.upsetrate_overall_bp)
