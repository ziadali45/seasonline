"""Youth travel supervision ratio cover.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TravelsupervisionBoard", "TravelsupervisionLine", "TravelsupervisionRow",
           "TravelsupervisionSummary", "travelsupervision_board", "travelsupervision_summary")


class TravelsupervisionRow(NamedTuple):
    """Declared youth travel supervision ratio cover facts for one row."""

    travelsupervision_row_name: str
    travelsupervision_row_journeys: int
    travelsupervision_row_supervised: int


class TravelsupervisionLine(NamedTuple):
    """Judged youth travel supervision ratio cover line for one row."""

    travelsupervision_line_name: str
    travelsupervision_line_journeys: int
    travelsupervision_line_supervised: int
    travelsupervision_line_rate_bp: int
    travelsupervision_line_spare: int
    travelsupervision_line_verdict: str


class TravelsupervisionBoard(NamedTuple):
    """All youth travel supervision ratio cover lines with the binding row named."""

    travelsupervision_lines: tuple[TravelsupervisionLine, ...]
    travelsupervision_binding: str
    travelsupervision_overall_bp: int
    travelsupervision_total_spare: int


class TravelsupervisionSummary(NamedTuple):
    """Headline youth travel supervision ratio cover summary for operators."""

    travelsupervision_summary_verdict: str
    travelsupervision_summary_binding: str
    travelsupervision_summary_overall_bp: int


def travelsupervision_board(rows: Sequence[TravelsupervisionRow], *,
                   travelsupervision_floor_bp: int = 9000) -> TravelsupervisionBoard:
    """Judge youth travel supervision ratio cover row by row against the floor."""
    travelsupervision_judged = judge_board(
        tuple((row.travelsupervision_row_name, row.travelsupervision_row_journeys,
               row.travelsupervision_row_supervised) for row in rows),
        floor_bp=travelsupervision_floor_bp,
        verdicts=("travelsupervision_unsupervised", "travelsupervision_thin",
                  "travelsupervision_supervised"),
        prefix="travelsupervision", binding_by_rate=True)
    return TravelsupervisionBoard(
        tuple(TravelsupervisionLine(*line) for line in travelsupervision_judged.judged_lines),
        travelsupervision_judged.judged_binding, travelsupervision_judged.judged_overall_bp,
        travelsupervision_judged.judged_total_diff)


def travelsupervision_summary(board: TravelsupervisionBoard, *,
                   travelsupervision_floor_bp: int = 9000) -> TravelsupervisionSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TravelsupervisionSummary(
        summary_verdict("travelsupervision", board.travelsupervision_overall_bp,
                        travelsupervision_floor_bp),
        board.travelsupervision_binding, board.travelsupervision_overall_bp)
