"""Trophy engraving turnaround against plan board."""

from seasonline.finals_trophy_engraving import (
    EngraveclockRow,
    engraveclock_board,
    engraveclock_summary,
)
from tests.factories import board_refusals


def test_engraveclock_rates_binding_and_summary() -> None:
    board = engraveclock_board((
        EngraveclockRow("cup", 30, 35),
        EngraveclockRow("medals", 90, 80),
        EngraveclockRow("plaques", 45, 45),
    ))
    assert [line.engraveclock_line_rate_bp
            for line in board.engraveclock_lines] == [11666, 8888, 10000]
    assert [line.engraveclock_line_verdict
            for line in board.engraveclock_lines] == [
        'engraveclock_late',
        'engraveclock_early',
        'engraveclock_ready']
    assert board.engraveclock_binding == "cup"
    assert board.engraveclock_overall_bp == 9696
    assert board.engraveclock_total_variance == -5
    summary = engraveclock_summary(board)
    assert summary.engraveclock_summary_verdict == "engraveclock_summary_watch"
    assert summary.engraveclock_summary_binding == "cup"
    assert summary.engraveclock_summary_overall_bp == 9696


def test_engraveclock_refusals() -> None:
    board_refusals("engraveclock", engraveclock_board, EngraveclockRow)
