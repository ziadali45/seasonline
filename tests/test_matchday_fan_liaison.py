"""Fan liaison officer cover against plan board."""

from seasonline.matchday_fan_liaison import (
    FanliaisonRow,
    fanliaison_board,
    fanliaison_summary,
)
from tests.factories import board_refusals


def test_fanliaison_rates_binding_and_summary() -> None:
    board = fanliaison_board((
        FanliaisonRow("upper tier", 14, 11),
        FanliaisonRow("lower tier", 20, 22),
        FanliaisonRow("hospitality tier", 8, 8),
    ))
    assert [line.fanliaison_line_rate_bp
            for line in board.fanliaison_lines] == [7857, 11000, 10000]
    assert [line.fanliaison_line_verdict
            for line in board.fanliaison_lines] == [
        'fanliaison_absent',
        'fanliaison_thin',
        'fanliaison_ready']
    assert board.fanliaison_binding == "lower tier"
    assert board.fanliaison_overall_bp == 9761
    assert board.fanliaison_total_variance == -1
    summary = fanliaison_summary(board)
    assert summary.fanliaison_summary_verdict == "fanliaison_summary_watch"
    assert summary.fanliaison_summary_binding == "lower tier"
    assert summary.fanliaison_summary_overall_bp == 9761


def test_fanliaison_refusals() -> None:
    board_refusals("fanliaison", fanliaison_board, FanliaisonRow)
