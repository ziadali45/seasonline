"""Ball crew post cover against plan board."""

from seasonline.matchday_ball_crew import (
    BallcrewRow,
    ballcrew_board,
    ballcrew_summary,
)
from tests.factories import board_refusals


def test_ballcrew_rates_binding_and_summary() -> None:
    board = ballcrew_board((
        BallcrewRow("gate a", 27, 24),
        BallcrewRow("gate b", 10, 12),
        BallcrewRow("gate c", 17, 17),
    ))
    assert [line.ballcrew_line_rate_bp
            for line in board.ballcrew_lines] == [8888, 12000, 10000]
    assert [line.ballcrew_line_verdict
            for line in board.ballcrew_lines] == [
        'ballcrew_dark',
        'ballcrew_thin',
        'ballcrew_ready']
    assert board.ballcrew_binding == "gate b"
    assert board.ballcrew_overall_bp == 9814
    assert board.ballcrew_total_variance == -1
    summary = ballcrew_summary(board)
    assert summary.ballcrew_summary_verdict == "ballcrew_summary_watch"
    assert summary.ballcrew_summary_binding == "gate b"
    assert summary.ballcrew_summary_overall_bp == 9814


def test_ballcrew_refusals() -> None:
    board_refusals("ballcrew", ballcrew_board, BallcrewRow)
