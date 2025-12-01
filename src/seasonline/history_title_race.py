"""Historical title race conversion by era.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("TitleraceBoard", "TitleraceLine", "TitleraceRow", "TitleraceSummary",
           "titlerace_board", "titlerace_summary")


class TitleraceRow(NamedTuple):
    """Declared historical title race conversion by era facts for one row."""

    titlerace_row_name: str
    titlerace_row_contenders: int
    titlerace_row_champions: int


class TitleraceLine(NamedTuple):
    """Judged historical title race conversion by era line for one row."""

    titlerace_line_name: str
    titlerace_line_contenders: int
    titlerace_line_champions: int
    titlerace_line_rate_bp: int
    titlerace_line_shortfall: int
    titlerace_line_verdict: str


class TitleraceBoard(NamedTuple):
    """All historical title race conversion by era lines with the binding row named."""

    titlerace_lines: tuple[TitleraceLine, ...]
    titlerace_binding: str
    titlerace_overall_bp: int
    titlerace_total_shortfall: int


class TitleraceSummary(NamedTuple):
    """Headline historical title race conversion by era summary for operators."""

    titlerace_summary_verdict: str
    titlerace_summary_binding: str
    titlerace_summary_overall_bp: int


def titlerace_board(rows: Sequence[TitleraceRow], *,
                   titlerace_floor_bp: int = 3000) -> TitleraceBoard:
    """Judge historical title race conversion by era row by row against the floor."""
    refuse_empty(rows, "titlerace_no_rows", "no titlerace rows declared")
    refuse_range(titlerace_floor_bp, 0, 10000, "titlerace_floor_range",
                 "titlerace floor", " basis points")
    judged: list[TitleraceLine] = []
    for row in rows:
        refuse_negative("titlerace_count_negative",
                        f"titlerace row {row.titlerace_row_name!r}",
                        row.titlerace_row_contenders, row.titlerace_row_champions)
        titlerace_rate = basis_points_of(row.titlerace_row_champions,
                                        row.titlerace_row_contenders)
        titlerace_diff = (row.titlerace_row_contenders
                         - row.titlerace_row_champions)
        titlerace_verdict = ("titlerace_absent" if not row.titlerace_row_contenders
                            else "titlerace_fading" if titlerace_rate < titlerace_floor_bp
                            else "titlerace_converting")
        judged.append(TitleraceLine(row.titlerace_row_name,
                                row.titlerace_row_contenders,
                                row.titlerace_row_champions, titlerace_rate,
                                titlerace_diff, titlerace_verdict))
    titlerace_binding_line = max(
        judged, key=lambda line: line.titlerace_line_shortfall)
    titlerace_overall = basis_points_of(rows[-1].titlerace_row_champions,
                                       rows[0].titlerace_row_contenders)
    return TitleraceBoard(tuple(judged),
                       titlerace_binding_line.titlerace_line_name,
                       titlerace_overall,
                       sum(line.titlerace_line_shortfall for line in judged))


def titlerace_summary(board: TitleraceBoard) -> TitleraceSummary:
    """Headline verdict: overall rate against the declared floor."""
    titlerace_headline = ("titlerace_summary_strong"
                         if board.titlerace_overall_bp >= 3000
                         else "titlerace_summary_watch")
    return TitleraceSummary(titlerace_headline, board.titlerace_binding,
                        board.titlerace_overall_bp)
