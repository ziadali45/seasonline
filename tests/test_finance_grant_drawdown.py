"""Grant drawdown against award by programme board."""

from seasonline.finance_grant_drawdown import (
    GrantdrawRow,
    grantdraw_board,
    grantdraw_summary,
)
from tests.factories import board_refusals


def test_grantdraw_rates_binding_and_summary() -> None:
    board = grantdraw_board((
        GrantdrawRow("facilities grant", 1500000, 1200000),
        GrantdrawRow("community grant", 600000, 360000),
        GrantdrawRow("academy grant", 900000, 810000),
    ))
    assert [line.grantdraw_line_rate_bp
            for line in board.grantdraw_lines] == [8000, 6000, 9000]
    assert [line.grantdraw_line_verdict
            for line in board.grantdraw_lines] == [
        'grantdraw_flowing',
        'grantdraw_slow',
        'grantdraw_flowing']
    assert board.grantdraw_binding == "facilities grant"
    assert board.grantdraw_overall_bp == 7900
    assert board.grantdraw_total_gap_cents == 630000
    summary = grantdraw_summary(board)
    assert summary.grantdraw_summary_verdict == "grantdraw_summary_watch"
    assert summary.grantdraw_summary_binding == "facilities grant"
    assert summary.grantdraw_summary_overall_bp == 7900


def test_grantdraw_refusals() -> None:
    board_refusals("grantdraw", grantdraw_board, GrantdrawRow)
