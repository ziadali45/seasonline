"""Finals accreditation desk fill by zone board."""

from seasonline.finals_accreditation_desks import (
    AccreditationfillRow,
    accreditationfill_board,
    accreditationfill_summary,
)
from tests.factories import board_refusals


def test_accreditationfill_rates_binding_and_summary() -> None:
    board = accreditationfill_board((
        AccreditationfillRow("media desk", 20, 19),
        AccreditationfillRow("team desk", 16, 13),
        AccreditationfillRow("official desk", 12, 12),
    ))
    assert [line.accreditationfill_line_rate_bp
            for line in board.accreditationfill_lines] == [9500, 8125, 10000]
    assert [line.accreditationfill_line_verdict
            for line in board.accreditationfill_lines] == [
        'accreditationfill_covered',
        'accreditationfill_thin',
        'accreditationfill_covered']
    assert board.accreditationfill_binding == "official desk"
    assert board.accreditationfill_overall_bp == 9166
    assert board.accreditationfill_total_spare == 4
    summary = accreditationfill_summary(board)
    assert summary.accreditationfill_summary_verdict == "accreditationfill_summary_strong"
    assert summary.accreditationfill_summary_binding == "official desk"
    assert summary.accreditationfill_summary_overall_bp == 9166


def test_accreditationfill_refusals() -> None:
    board_refusals("accreditationfill", accreditationfill_board, AccreditationfillRow)
