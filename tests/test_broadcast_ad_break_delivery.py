"""Advert break delivery against booked spots board."""

from seasonline.broadcast_ad_break_delivery import (
    AdbreakfillRow,
    adbreakfill_board,
    adbreakfill_summary,
)
from tests.factories import refusal_batch


def test_adbreakfill_rates_binding_and_summary() -> None:
    board = adbreakfill_board((
        AdbreakfillRow("pre match breaks", 40, 39),
        AdbreakfillRow("half time breaks", 24, 21),
        AdbreakfillRow("post match breaks", 32, 32),
    ))
    assert [line.adbreakfill_line_rate_bp
            for line in board.adbreakfill_lines] == [9750, 8750, 10000]
    assert [line.adbreakfill_line_verdict
            for line in board.adbreakfill_lines] == [
        'adbreakfill_delivered',
        'adbreakfill_short',
        'adbreakfill_delivered']
    assert board.adbreakfill_binding == "post match breaks"
    assert board.adbreakfill_overall_bp == 9583
    assert board.adbreakfill_total_spare == 4
    summary = adbreakfill_summary(board)
    assert summary.adbreakfill_summary_verdict == "adbreakfill_summary_strong"
    assert summary.adbreakfill_summary_binding == "post match breaks"
    assert summary.adbreakfill_summary_overall_bp == 9583


def test_adbreakfill_refusals() -> None:
    with refusal_batch("adbreakfill_refusals") as case:
        case("adbreakfill_no_rows", lambda: adbreakfill_board(()))
        case("adbreakfill_count_negative",
             lambda: adbreakfill_board((AdbreakfillRow("probe", -1, 0),)))
        case("adbreakfill_floor_range",
             lambda: adbreakfill_board((AdbreakfillRow("probe", 10, 5),),
                                    adbreakfill_floor_bp=10001))
