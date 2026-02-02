"""Youth travel supervision ratio cover.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TravelcoverBoard", "TravelcoverLine", "TravelcoverRow",
           "TravelcoverSummary", "travelcover_board", "travelcover_summary")


class TravelcoverRow(NamedTuple):
    """Declared youth travel supervision ratio cover facts for one row."""

    travelcover_row_name: str
    travelcover_row_journeys: int
    travelcover_row_supervised: int


class TravelcoverLine(NamedTuple):
    """Judged youth travel supervision ratio cover line for one row."""

    travelcover_line_name: str
    travelcover_line_journeys: int
    travelcover_line_supervised: int
    travelcover_line_rate_bp: int
    travelcover_line_spare: int
    travelcover_line_verdict: str


class TravelcoverBoard(NamedTuple):
    """All youth travel supervision ratio cover lines with the binding row named."""

    travelcover_lines: tuple[TravelcoverLine, ...]
    travelcover_binding: str
    travelcover_overall_bp: int
    travelcover_total_spare: int


class TravelcoverSummary(NamedTuple):
    """Headline youth travel supervision ratio cover summary for operators."""

    travelcover_summary_verdict: str
    travelcover_summary_binding: str
    travelcover_summary_overall_bp: int


def travelcover_board(rows: Sequence[TravelcoverRow], *,
                   travelcover_floor_bp: int = 9000) -> TravelcoverBoard:
    """Judge youth travel supervision ratio cover row by row against the floor."""
    travelcover_judged = judge_board(
        tuple((row.travelcover_row_name, row.travelcover_row_journeys,
               row.travelcover_row_supervised) for row in rows),
        floor_bp=travelcover_floor_bp,
        verdicts=("travelcover_unsupervised", "travelcover_thin", "travelcover_supervised"),
        prefix="travelcover", binding_by_rate=True)
    return TravelcoverBoard(
        tuple(TravelcoverLine(*line) for line in travelcover_judged.judged_lines),
        travelcover_judged.judged_binding, travelcover_judged.judged_overall_bp,
        travelcover_judged.judged_total_diff)


def travelcover_summary(board: TravelcoverBoard, *,
                   travelcover_floor_bp: int = 9000) -> TravelcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TravelcoverSummary(
        summary_verdict("travelcover", board.travelcover_overall_bp,
                        travelcover_floor_bp),
        board.travelcover_binding, board.travelcover_overall_bp)
