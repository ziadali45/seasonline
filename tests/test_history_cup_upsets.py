"""Cup upset rate by round across seasons board."""

from seasonline.history_cup_upsets import (
    UpsetrateRow,
    upsetrate_board,
    upsetrate_summary,
)
from tests.factories import refusal_batch


def test_upsetrate_rates_binding_and_summary() -> None:
    board = upsetrate_board((
        UpsetrateRow("early rounds", 200, 50),
        UpsetrateRow("quarter finals", 80, 12),
        UpsetrateRow("semi finals", 40, 6),
    ))
    assert [line.upsetrate_line_rate_bp
            for line in board.upsetrate_lines] == [2500, 1500, 1500]
    assert [line.upsetrate_line_verdict
            for line in board.upsetrate_lines] == [
        'upsetrate_volatile',
        'upsetrate_rare',
        'upsetrate_rare']
    assert board.upsetrate_binding == "early rounds"
    assert board.upsetrate_overall_bp == 2125
    assert board.upsetrate_total_failed == 252
    summary = upsetrate_summary(board)
    assert summary.upsetrate_summary_verdict == "upsetrate_summary_strong"
    assert summary.upsetrate_summary_binding == "early rounds"
    assert summary.upsetrate_summary_overall_bp == 2125


def test_upsetrate_refusals() -> None:
    with refusal_batch("upsetrate_refusals") as case:
        case("upsetrate_no_rows", lambda: upsetrate_board(()))
        case("upsetrate_count_negative",
             lambda: upsetrate_board((UpsetrateRow("probe", -1, 0),)))
        case("upsetrate_floor_range",
             lambda: upsetrate_board((UpsetrateRow("probe", 10, 5),),
                                    upsetrate_floor_bp=10001))
