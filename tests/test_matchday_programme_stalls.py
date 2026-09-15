"""Programme stall coverage against plan board."""

from seasonline.matchday_programme_stalls import (
    ProgrammestallRow,
    programmestall_board,
    programmestall_summary,
)
from tests.factories import board_refusals


def test_programmestall_rates_binding_and_summary() -> None:
    board = programmestall_board((
        ProgrammestallRow("upper tier", 26, 23),
        ProgrammestallRow("lower tier", 20, 22),
        ProgrammestallRow("hospitality tier", 14, 14),
    ))
    assert [line.programmestall_line_rate_bp
            for line in board.programmestall_lines] == [8846, 11000, 10000]
    assert [line.programmestall_line_verdict
            for line in board.programmestall_lines] == [
        'programmestall_dark',
        'programmestall_thin',
        'programmestall_ready']
    assert board.programmestall_binding == "lower tier"
    assert board.programmestall_overall_bp == 9833
    assert board.programmestall_total_variance == -1
    summary = programmestall_summary(board)
    assert summary.programmestall_summary_verdict == "programmestall_summary_watch"
    assert summary.programmestall_summary_binding == "lower tier"
    assert summary.programmestall_summary_overall_bp == 9833


def test_programmestall_refusals() -> None:
    board_refusals("programmestall", programmestall_board, ProgrammestallRow)
