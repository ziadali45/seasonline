"""Promoted club survival by decade.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SurvivalrateBoard", "SurvivalrateLine", "SurvivalrateRow", "SurvivalrateSummary",
           "survivalrate_board", "survivalrate_summary")


class SurvivalrateRow(NamedTuple):
    """Declared promoted club survival by decade facts for one row."""

    survivalrate_row_name: str
    survivalrate_row_promoted: int
    survivalrate_row_survived: int


class SurvivalrateLine(NamedTuple):
    """Judged promoted club survival by decade line for one row."""

    survivalrate_line_name: str
    survivalrate_line_promoted: int
    survivalrate_line_survived: int
    survivalrate_line_rate_bp: int
    survivalrate_line_shortfall: int
    survivalrate_line_verdict: str


class SurvivalrateBoard(NamedTuple):
    """All promoted club survival by decade lines with the binding row named."""

    survivalrate_lines: tuple[SurvivalrateLine, ...]
    survivalrate_binding: str
    survivalrate_overall_bp: int
    survivalrate_total_shortfall: int


class SurvivalrateSummary(NamedTuple):
    """Headline promoted club survival by decade summary for operators."""

    survivalrate_summary_verdict: str
    survivalrate_summary_binding: str
    survivalrate_summary_overall_bp: int


def survivalrate_board(rows: Sequence[SurvivalrateRow], *,
                   survivalrate_floor_bp: int = 5000) -> SurvivalrateBoard:
    """Judge promoted club survival by decade row by row against the floor."""
    refuse_empty(rows, "survivalrate_no_rows", "no survivalrate rows declared")
    refuse_range(survivalrate_floor_bp, 0, 10000, "survivalrate_floor_range",
                 "survivalrate floor", " basis points")
    judged: list[SurvivalrateLine] = []
    for row in rows:
        refuse_negative("survivalrate_count_negative",
                        f"survivalrate row {row.survivalrate_row_name!r}",
                        row.survivalrate_row_promoted, row.survivalrate_row_survived)
        survivalrate_rate = basis_points_of(row.survivalrate_row_survived,
                                        row.survivalrate_row_promoted)
        survivalrate_diff = (row.survivalrate_row_promoted
                         - row.survivalrate_row_survived)
        survivalrate_verdict = ("survivalrate_absent" if not row.survivalrate_row_promoted
                            else "survivalrate_fragile" if survivalrate_rate < survivalrate_floor_bp
                            else "survivalrate_established")
        judged.append(SurvivalrateLine(row.survivalrate_row_name,
                                row.survivalrate_row_promoted,
                                row.survivalrate_row_survived, survivalrate_rate,
                                survivalrate_diff, survivalrate_verdict))
    survivalrate_binding_line = max(
        judged, key=lambda line: line.survivalrate_line_shortfall)
    survivalrate_overall = basis_points_of(rows[-1].survivalrate_row_survived,
                                       rows[0].survivalrate_row_promoted)
    return SurvivalrateBoard(tuple(judged),
                       survivalrate_binding_line.survivalrate_line_name,
                       survivalrate_overall,
                       sum(line.survivalrate_line_shortfall for line in judged))


def survivalrate_summary(board: SurvivalrateBoard) -> SurvivalrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    survivalrate_headline = ("survivalrate_summary_strong"
                         if board.survivalrate_overall_bp >= 5000
                         else "survivalrate_summary_watch")
    return SurvivalrateSummary(survivalrate_headline, board.survivalrate_binding,
                        board.survivalrate_overall_bp)
