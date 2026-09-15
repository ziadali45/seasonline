"""Broadcast interview slot fill by window board."""

from seasonline.broadcast_interview_slots import (
    InterviewfillRow,
    interviewfill_board,
    interviewfill_summary,
)
from tests.factories import board_refusals


def test_interviewfill_rates_binding_and_summary() -> None:
    board = interviewfill_board((
        InterviewfillRow("pre match", 12, 10),
        InterviewfillRow("half time", 6, 4),
        InterviewfillRow("post match", 16, 15),
    ))
    assert [line.interviewfill_line_rate_bp
            for line in board.interviewfill_lines] == [8333, 6666, 9375]
    assert [line.interviewfill_line_verdict
            for line in board.interviewfill_lines] == [
        'interviewfill_full',
        'interviewfill_quiet',
        'interviewfill_full']
    assert board.interviewfill_binding == "post match"
    assert board.interviewfill_overall_bp == 8529
    assert board.interviewfill_total_spare == 5
    summary = interviewfill_summary(board)
    assert summary.interviewfill_summary_verdict == "interviewfill_summary_strong"
    assert summary.interviewfill_summary_binding == "post match"
    assert summary.interviewfill_summary_overall_bp == 8529


def test_interviewfill_refusals() -> None:
    board_refusals("interviewfill", interviewfill_board, InterviewfillRow)
