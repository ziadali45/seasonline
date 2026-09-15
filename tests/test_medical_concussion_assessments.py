"""Concussion assessment completion against plan board."""

from seasonline.medical_concussion_assessments import (
    ConcussioncheckRow,
    concussioncheck_board,
    concussioncheck_summary,
)
from tests.factories import board_refusals


def test_concussioncheck_rates_binding_and_summary() -> None:
    board = concussioncheck_board((
        ConcussioncheckRow("matchday one", 29, 26),
        ConcussioncheckRow("matchday two", 20, 22),
        ConcussioncheckRow("matchday three", 17, 17),
    ))
    assert [line.concussioncheck_line_rate_bp
            for line in board.concussioncheck_lines] == [8965, 11000, 10000]
    assert [line.concussioncheck_line_verdict
            for line in board.concussioncheck_lines] == [
        'concussioncheck_missed',
        'concussioncheck_partial',
        'concussioncheck_complete']
    assert board.concussioncheck_binding == "matchday two"
    assert board.concussioncheck_overall_bp == 9848
    assert board.concussioncheck_total_variance == -1
    summary = concussioncheck_summary(board)
    assert summary.concussioncheck_summary_verdict == "concussioncheck_summary_watch"
    assert summary.concussioncheck_summary_binding == "matchday two"
    assert summary.concussioncheck_summary_overall_bp == 9848


def test_concussioncheck_refusals() -> None:
    board_refusals("concussioncheck", concussioncheck_board, ConcussioncheckRow)
