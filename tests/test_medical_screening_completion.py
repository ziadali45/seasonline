"""Player screening completion against plan board."""

from seasonline.medical_screening_completion import (
    ScreeningcoverRow,
    screeningcover_board,
    screeningcover_summary,
)
from tests.factories import board_refusals


def test_screeningcover_rates_binding_and_summary() -> None:
    board = screeningcover_board((
        ScreeningcoverRow("first team", 22, 19),
        ScreeningcoverRow("reserve team", 15, 17),
        ScreeningcoverRow("academy team", 14, 14),
    ))
    assert [line.screeningcover_line_rate_bp
            for line in board.screeningcover_lines] == [8636, 11333, 10000]
    assert [line.screeningcover_line_verdict
            for line in board.screeningcover_lines] == [
        'screeningcover_missed',
        'screeningcover_partial',
        'screeningcover_complete']
    assert board.screeningcover_binding == "reserve team"
    assert board.screeningcover_overall_bp == 9803
    assert board.screeningcover_total_variance == -1
    summary = screeningcover_summary(board)
    assert summary.screeningcover_summary_verdict == "screeningcover_summary_watch"
    assert summary.screeningcover_summary_binding == "reserve team"
    assert summary.screeningcover_summary_overall_bp == 9803


def test_screeningcover_refusals() -> None:
    board_refusals("screeningcover", screeningcover_board, ScreeningcoverRow)
