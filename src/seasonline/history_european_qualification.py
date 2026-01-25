"""European qualification conversion by era.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("EuroqualBoard", "EuroqualLine", "EuroqualRow",
           "EuroqualSummary", "euroqual_board", "euroqual_summary")


class EuroqualRow(NamedTuple):
    """Declared european qualification conversion by era facts for one row."""

    euroqual_row_name: str
    euroqual_row_entrants: int
    euroqual_row_qualified: int


class EuroqualLine(NamedTuple):
    """Judged european qualification conversion by era line for one row."""

    euroqual_line_name: str
    euroqual_line_entrants: int
    euroqual_line_qualified: int
    euroqual_line_rate_bp: int
    euroqual_line_shortfall: int
    euroqual_line_verdict: str


class EuroqualBoard(NamedTuple):
    """All european qualification conversion by era lines with the binding row named."""

    euroqual_lines: tuple[EuroqualLine, ...]
    euroqual_binding: str
    euroqual_overall_bp: int
    euroqual_total_shortfall: int


class EuroqualSummary(NamedTuple):
    """Headline european qualification conversion by era summary for operators."""

    euroqual_summary_verdict: str
    euroqual_summary_binding: str
    euroqual_summary_overall_bp: int


def euroqual_board(rows: Sequence[EuroqualRow], *,
                   euroqual_floor_bp: int = 4000) -> EuroqualBoard:
    """Judge european qualification conversion by era row by row against the floor."""
    euroqual_judged = judge_board(
        tuple((row.euroqual_row_name, row.euroqual_row_entrants,
               row.euroqual_row_qualified) for row in rows),
        floor_bp=euroqual_floor_bp,
        verdicts=("euroqual_absent", "euroqual_narrow", "euroqual_regular"),
        prefix="euroqual", end_to_end=True)
    return EuroqualBoard(
        tuple(EuroqualLine(*line) for line in euroqual_judged.judged_lines),
        euroqual_judged.judged_binding, euroqual_judged.judged_overall_bp,
        euroqual_judged.judged_total_diff)


def euroqual_summary(board: EuroqualBoard, *,
                   euroqual_floor_bp: int = 4000) -> EuroqualSummary:
    """Headline verdict: overall rate against the declared floor."""
    return EuroqualSummary(
        summary_verdict("euroqual", board.euroqual_overall_bp,
                        euroqual_floor_bp),
        board.euroqual_binding, board.euroqual_overall_bp)
