"""Broadcast archive ingest completion by season.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("IngestrateBoard", "IngestrateLine", "IngestrateRow",
           "IngestrateSummary", "ingestrate_board", "ingestrate_summary")


class IngestrateRow(NamedTuple):
    """Declared broadcast archive ingest completion by season facts for one row."""

    ingestrate_row_name: str
    ingestrate_row_matches: int
    ingestrate_row_ingested: int


class IngestrateLine(NamedTuple):
    """Judged broadcast archive ingest completion by season line for one row."""

    ingestrate_line_name: str
    ingestrate_line_matches: int
    ingestrate_line_ingested: int
    ingestrate_line_rate_bp: int
    ingestrate_line_shortfall: int
    ingestrate_line_verdict: str


class IngestrateBoard(NamedTuple):
    """All broadcast archive ingest completion by season lines with the binding row named."""

    ingestrate_lines: tuple[IngestrateLine, ...]
    ingestrate_binding: str
    ingestrate_overall_bp: int
    ingestrate_total_shortfall: int


class IngestrateSummary(NamedTuple):
    """Headline broadcast archive ingest completion by season summary for operators."""

    ingestrate_summary_verdict: str
    ingestrate_summary_binding: str
    ingestrate_summary_overall_bp: int


def ingestrate_board(rows: Sequence[IngestrateRow], *,
                   ingestrate_floor_bp: int = 9000) -> IngestrateBoard:
    """Judge broadcast archive ingest completion by season row by row against the floor."""
    ingestrate_judged = judge_board(
        tuple((row.ingestrate_row_name, row.ingestrate_row_matches,
               row.ingestrate_row_ingested) for row in rows),
        floor_bp=ingestrate_floor_bp,
        verdicts=("ingestrate_unstarted", "ingestrate_backlogged", "ingestrate_archived"),
        prefix="ingestrate", end_to_end=True)
    return IngestrateBoard(
        tuple(IngestrateLine(*line) for line in ingestrate_judged.judged_lines),
        ingestrate_judged.judged_binding, ingestrate_judged.judged_overall_bp,
        ingestrate_judged.judged_total_diff)


def ingestrate_summary(board: IngestrateBoard, *,
                   ingestrate_floor_bp: int = 9000) -> IngestrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return IngestrateSummary(
        summary_verdict("ingestrate", board.ingestrate_overall_bp,
                        ingestrate_floor_bp),
        board.ingestrate_binding, board.ingestrate_overall_bp)
