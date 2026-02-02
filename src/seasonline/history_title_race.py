"""Historical title race conversion by era.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TitleraceBoard", "TitleraceLine", "TitleraceRow",
           "TitleraceSummary", "titlerace_board", "titlerace_summary")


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
    titlerace_judged = judge_board(
        tuple((row.titlerace_row_name, row.titlerace_row_contenders,
               row.titlerace_row_champions) for row in rows),
        floor_bp=titlerace_floor_bp,
        verdicts=("titlerace_absent", "titlerace_fading", "titlerace_converting"),
        prefix="titlerace", end_to_end=True)
    return TitleraceBoard(
        tuple(TitleraceLine(*line) for line in titlerace_judged.judged_lines),
        titlerace_judged.judged_binding, titlerace_judged.judged_overall_bp,
        titlerace_judged.judged_total_diff)


def titlerace_summary(board: TitleraceBoard, *,
                   titlerace_floor_bp: int = 3000) -> TitleraceSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TitleraceSummary(
        summary_verdict("titlerace", board.titlerace_overall_bp,
                        titlerace_floor_bp),
        board.titlerace_binding, board.titlerace_overall_bp)
