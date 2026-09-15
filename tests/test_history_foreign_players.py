"""Foreign player share by era board."""

from seasonline.history_foreign_players import (
    ForeignshareRow,
    foreignshare_board,
    foreignshare_summary,
)
from tests.factories import board_refusals


def test_foreignshare_rates_binding_and_summary() -> None:
    board = foreignshare_board((
        ForeignshareRow("founding era", 500, 50),
        ForeignshareRow("expansion era", 600, 240),
        ForeignshareRow("modern era", 700, 420),
    ))
    assert [line.foreignshare_line_rate_bp
            for line in board.foreignshare_lines] == [1000, 4000, 6000]
    assert [line.foreignshare_line_verdict
            for line in board.foreignshare_lines] == [
        'foreignshare_narrow',
        'foreignshare_open',
        'foreignshare_open']
    assert board.foreignshare_binding == "founding era"
    assert board.foreignshare_overall_bp == 3944
    assert board.foreignshare_total_failed == 1090
    summary = foreignshare_summary(board)
    assert summary.foreignshare_summary_verdict == "foreignshare_summary_watch"
    assert summary.foreignshare_summary_binding == "founding era"
    assert summary.foreignshare_summary_overall_bp == 3944


def test_foreignshare_refusals() -> None:
    board_refusals("foreignshare", foreignshare_board, ForeignshareRow)
