"""Debt service cover by facility board."""

from seasonline.finance_debt_service import (
    DebtcoverRow,
    debtcover_board,
    debtcover_summary,
)
from tests.factories import refusal_batch


def test_debtcover_rates_binding_and_summary() -> None:
    board = debtcover_board((
        DebtcoverRow("stadium loan", 1200000, 1200000),
        DebtcoverRow("training ground loan", 600000, 480000),
        DebtcoverRow("overdraft", 300000, 210000),
    ))
    assert [line.debtcover_line_rate_bp
            for line in board.debtcover_lines] == [10000, 8000, 7000]
    assert [line.debtcover_line_verdict
            for line in board.debtcover_lines] == [
        'debtcover_serviced',
        'debtcover_tight',
        'debtcover_tight']
    assert board.debtcover_binding == "training ground loan"
    assert board.debtcover_overall_bp == 9000
    assert board.debtcover_total_gap_cents == 210000
    summary = debtcover_summary(board)
    assert summary.debtcover_summary_verdict == "debtcover_summary_strong"
    assert summary.debtcover_summary_binding == "training ground loan"
    assert summary.debtcover_summary_overall_bp == 9000


def test_debtcover_refusals() -> None:
    with refusal_batch("debtcover_refusals") as case:
        case("debtcover_no_rows", lambda: debtcover_board(()))
        case("debtcover_count_negative",
             lambda: debtcover_board((DebtcoverRow("probe", -1, 0),)))
        case("debtcover_floor_range",
             lambda: debtcover_board((DebtcoverRow("probe", 10, 5),),
                                    debtcover_floor_bp=10001))
