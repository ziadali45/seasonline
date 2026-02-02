"""Finals accreditation desk fill by zone board."""

from seasonline.finals_accreditation_desks import (
    AccreditationfillRow,
    accreditationfill_board,
    accreditationfill_summary,
)
from tests.factories import refusal_batch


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
    with refusal_batch("accreditationfill_refusals") as case:
        case("accreditationfill_no_rows", lambda: accreditationfill_board(()))
        case("accreditationfill_count_negative",
             lambda: accreditationfill_board((AccreditationfillRow("probe", -1, 0),)))
        case("accreditationfill_floor_range",
             lambda: accreditationfill_board((AccreditationfillRow("probe", 10, 5),),
                                    accreditationfill_floor_bp=10001))
