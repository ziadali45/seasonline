"""Online safety moderation cover by channel board."""

from seasonline.safeguarding_online_safety import (
    OnlinecoverRow,
    onlinecover_board,
    onlinecover_summary,
)
from tests.factories import refusal_batch


def test_onlinecover_rates_binding_and_summary() -> None:
    board = onlinecover_board((
        OnlinecoverRow("academy channels", 20, 19),
        OnlinecoverRow("fan channels", 12, 9),
        OnlinecoverRow("player channels", 30, 28),
    ))
    assert [line.onlinecover_line_rate_bp
            for line in board.onlinecover_lines] == [9500, 7500, 9333]
    assert [line.onlinecover_line_verdict
            for line in board.onlinecover_lines] == [
        'onlinecover_moderated',
        'onlinecover_exposed',
        'onlinecover_moderated']
    assert board.onlinecover_binding == "fan channels"
    assert board.onlinecover_overall_bp == 9032
    assert board.onlinecover_total_failed == 6
    summary = onlinecover_summary(board)
    assert summary.onlinecover_summary_verdict == "onlinecover_summary_strong"
    assert summary.onlinecover_summary_binding == "fan channels"
    assert summary.onlinecover_summary_overall_bp == 9032


def test_onlinecover_refusals() -> None:
    with refusal_batch("onlinecover_refusals") as case:
        case("onlinecover_no_rows", lambda: onlinecover_board(()))
        case("onlinecover_count_negative",
             lambda: onlinecover_board((OnlinecoverRow("probe", -1, 0),)))
        case("onlinecover_floor_range",
             lambda: onlinecover_board((OnlinecoverRow("probe", 10, 5),),
                                    onlinecover_floor_bp=10001))
