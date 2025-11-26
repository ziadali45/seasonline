"""Finals merchandise stock cover by line board."""

from seasonline.finals_merch_stock import MerchcoverRow, merchcover_board, merchcover_summary
from tests.factories import refusal_batch


def test_merchcover_rates_binding_and_summary() -> None:
    board = merchcover_board((
        MerchcoverRow("scarves", 120000, 90000),
        MerchcoverRow("programmes", 80000, 76000),
        MerchcoverRow("shirts", 200000, 150000),
    ))
    assert [line.merchcover_line_rate_bp for line in board.merchcover_lines] == [7500, 9500, 7500]
    assert [line.merchcover_line_verdict
            for line in board.merchcover_lines] == [
        'merchcover_short',
        'merchcover_stocked',
        'merchcover_short']
    assert board.merchcover_binding == "shirts"
    assert board.merchcover_overall_bp == 7900
    assert board.merchcover_total_gap_cents == 84000
    summary = merchcover_summary(board)
    assert summary.merchcover_summary_verdict == "merchcover_summary_watch"
    assert summary.merchcover_summary_binding == "shirts"
    assert summary.merchcover_summary_overall_bp == 7900


def test_merchcover_refusals() -> None:
    with refusal_batch("merchcover_refusals") as case:
        case("merchcover_no_rows", lambda: merchcover_board(()))
        case("merchcover_count_negative",
             lambda: merchcover_board((MerchcoverRow("probe", -1, 0),)))
        case("merchcover_floor_range",
             lambda: merchcover_board((MerchcoverRow("probe", 10, 5),),
                                    merchcover_floor_bp=10001))
