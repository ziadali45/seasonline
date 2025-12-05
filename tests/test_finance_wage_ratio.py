"""Club wage bill against revenue by stream board."""

from seasonline.finance_wage_ratio import (
    WageratioRow,
    wageratio_board,
    wageratio_summary,
)
from tests.factories import refusal_batch


def test_wageratio_rates_binding_and_summary() -> None:
    board = wageratio_board((
        WageratioRow("matchday", 4000000, 2600000),
        WageratioRow("broadcast", 9000000, 5400000),
        WageratioRow("commercial", 3000000, 2400000),
    ))
    assert [line.wageratio_line_rate_bp
            for line in board.wageratio_lines] == [6500, 6000, 8000]
    assert [line.wageratio_line_verdict
            for line in board.wageratio_lines] == [
        'wageratio_stretched',
        'wageratio_stretched',
        'wageratio_balanced']
    assert board.wageratio_binding == "broadcast"
    assert board.wageratio_overall_bp == 6500
    assert board.wageratio_total_gap_cents == 5600000
    summary = wageratio_summary(board)
    assert summary.wageratio_summary_verdict == "wageratio_summary_watch"
    assert summary.wageratio_summary_binding == "broadcast"
    assert summary.wageratio_summary_overall_bp == 6500


def test_wageratio_refusals() -> None:
    with refusal_batch("wageratio_refusals") as case:
        case("wageratio_no_rows", lambda: wageratio_board(()))
        case("wageratio_count_negative",
             lambda: wageratio_board((WageratioRow("probe", -1, 0),)))
        case("wageratio_floor_range",
             lambda: wageratio_board((WageratioRow("probe", 10, 5),),
                                    wageratio_floor_bp=10001))
