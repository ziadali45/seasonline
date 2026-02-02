"""Clean sheet rate by defensive era board."""

from seasonline.history_clean_sheets import (
    SheetrateRow,
    sheetrate_board,
    sheetrate_summary,
)
from tests.factories import refusal_batch


def test_sheetrate_rates_binding_and_summary() -> None:
    board = sheetrate_board((
        SheetrateRow("founding era", 200, 50),
        SheetrateRow("defensive era", 200, 80),
        SheetrateRow("modern era", 200, 66),
    ))
    assert [line.sheetrate_line_rate_bp
            for line in board.sheetrate_lines] == [2500, 4000, 3300]
    assert [line.sheetrate_line_verdict
            for line in board.sheetrate_lines] == [
        'sheetrate_open',
        'sheetrate_solid',
        'sheetrate_solid']
    assert board.sheetrate_binding == "founding era"
    assert board.sheetrate_overall_bp == 3266
    assert board.sheetrate_total_failed == 404
    summary = sheetrate_summary(board)
    assert summary.sheetrate_summary_verdict == "sheetrate_summary_strong"
    assert summary.sheetrate_summary_binding == "founding era"
    assert summary.sheetrate_summary_overall_bp == 3266


def test_sheetrate_refusals() -> None:
    with refusal_batch("sheetrate_refusals") as case:
        case("sheetrate_no_rows", lambda: sheetrate_board(()))
        case("sheetrate_count_negative",
             lambda: sheetrate_board((SheetrateRow("probe", -1, 0),)))
        case("sheetrate_floor_range",
             lambda: sheetrate_board((SheetrateRow("probe", 10, 5),),
                                    sheetrate_floor_bp=10001))
