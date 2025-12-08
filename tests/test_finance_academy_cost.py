"""Academy cost recovery by age group board."""

from seasonline.finance_academy_cost import (
    AcademycostRow,
    academycost_board,
    academycost_summary,
)
from tests.factories import refusal_batch


def test_academycost_rates_binding_and_summary() -> None:
    board = academycost_board((
        AcademycostRow("foundation phase", 800000, 320000),
        AcademycostRow("youth phase", 1200000, 840000),
        AcademycostRow("professional phase", 1500000, 1200000),
    ))
    assert [line.academycost_line_rate_bp
            for line in board.academycost_lines] == [4000, 7000, 8000]
    assert [line.academycost_line_verdict
            for line in board.academycost_lines] == [
        'academycost_subsidised',
        'academycost_recovering',
        'academycost_recovering']
    assert board.academycost_binding == "foundation phase"
    assert board.academycost_overall_bp == 6742
    assert board.academycost_total_gap_cents == 1140000
    summary = academycost_summary(board)
    assert summary.academycost_summary_verdict == "academycost_summary_strong"
    assert summary.academycost_summary_binding == "foundation phase"
    assert summary.academycost_summary_overall_bp == 6742


def test_academycost_refusals() -> None:
    with refusal_batch("academycost_refusals") as case:
        case("academycost_no_rows", lambda: academycost_board(()))
        case("academycost_count_negative",
             lambda: academycost_board((AcademycostRow("probe", -1, 0),)))
        case("academycost_floor_range",
             lambda: academycost_board((AcademycostRow("probe", 10, 5),),
                                    academycost_floor_bp=10001))
