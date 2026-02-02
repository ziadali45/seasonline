"""Insurance premium cover by policy board."""

from seasonline.finance_insurance_premium import (
    PremiumcoverRow,
    premiumcover_board,
    premiumcover_summary,
)
from tests.factories import refusal_batch


def test_premiumcover_rates_binding_and_summary() -> None:
    board = premiumcover_board((
        PremiumcoverRow("stadium policy", 450000, 450000),
        PremiumcoverRow("player policy", 800000, 720000),
        PremiumcoverRow("event policy", 250000, 200000),
    ))
    assert [line.premiumcover_line_rate_bp
            for line in board.premiumcover_lines] == [10000, 9000, 8000]
    assert [line.premiumcover_line_verdict
            for line in board.premiumcover_lines] == [
        'premiumcover_covered',
        'premiumcover_partial',
        'premiumcover_partial']
    assert board.premiumcover_binding == "player policy"
    assert board.premiumcover_overall_bp == 9133
    assert board.premiumcover_total_gap_cents == 130000
    summary = premiumcover_summary(board)
    assert summary.premiumcover_summary_verdict == "premiumcover_summary_watch"
    assert summary.premiumcover_summary_binding == "player policy"
    assert summary.premiumcover_summary_overall_bp == 9133


def test_premiumcover_refusals() -> None:
    with refusal_batch("premiumcover_refusals") as case:
        case("premiumcover_no_rows", lambda: premiumcover_board(()))
        case("premiumcover_count_negative",
             lambda: premiumcover_board((PremiumcoverRow("probe", -1, 0),)))
        case("premiumcover_floor_range",
             lambda: premiumcover_board((PremiumcoverRow("probe", 10, 5),),
                                    premiumcover_floor_bp=10001))
