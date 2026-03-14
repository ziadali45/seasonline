"""Kit transport van cover against plan board."""

from seasonline.travel_kit_transport import (
    KitvanRow,
    kitvan_board,
    kitvan_summary,
)
from tests.factories import refusal_batch


def test_kitvan_rates_binding_and_summary() -> None:
    board = kitvan_board((
        KitvanRow("gate a", 27, 24),
        KitvanRow("gate b", 10, 12),
        KitvanRow("gate c", 11, 11),
    ))
    assert [line.kitvan_line_rate_bp
            for line in board.kitvan_lines] == [8888, 12000, 10000]
    assert [line.kitvan_line_verdict
            for line in board.kitvan_lines] == [
        'kitvan_absent',
        'kitvan_thin',
        'kitvan_ready']
    assert board.kitvan_binding == "gate b"
    assert board.kitvan_overall_bp == 9791
    assert board.kitvan_total_variance == -1
    summary = kitvan_summary(board)
    assert summary.kitvan_summary_verdict == "kitvan_summary_watch"
    assert summary.kitvan_summary_binding == "gate b"
    assert summary.kitvan_summary_overall_bp == 9791


def test_kitvan_refusals() -> None:
    with refusal_batch("kitvan_refusals") as case:
        case("kitvan_no_rows", lambda: kitvan_board(()))
        case("kitvan_count_negative",
             lambda: kitvan_board((KitvanRow("probe", -1, 0),)))
        case("kitvan_floor_range",
             lambda: kitvan_board((KitvanRow("probe", 10, 5),),
                                    kitvan_floor_bp=10001))
