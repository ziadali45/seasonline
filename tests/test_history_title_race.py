"""Historical title race conversion by era board."""

from seasonline.history_title_race import (
    TitleraceRow,
    titlerace_board,
    titlerace_summary,
)
from tests.factories import refusal_batch


def test_titlerace_rates_binding_and_summary() -> None:
    board = titlerace_board((
        TitleraceRow("founding era", 20, 8),
        TitleraceRow("expansion era", 30, 9),
        TitleraceRow("modern era", 25, 12),
    ))
    assert [line.titlerace_line_rate_bp
            for line in board.titlerace_lines] == [4000, 3000, 4800]
    assert [line.titlerace_line_verdict
            for line in board.titlerace_lines] == [
        'titlerace_converting',
        'titlerace_converting',
        'titlerace_converting']
    assert board.titlerace_binding == "expansion era"
    assert board.titlerace_overall_bp == 6000
    assert board.titlerace_total_shortfall == 46
    summary = titlerace_summary(board)
    assert summary.titlerace_summary_verdict == "titlerace_summary_strong"
    assert summary.titlerace_summary_binding == "expansion era"
    assert summary.titlerace_summary_overall_bp == 6000


def test_titlerace_refusals() -> None:
    with refusal_batch("titlerace_refusals") as case:
        case("titlerace_no_rows", lambda: titlerace_board(()))
        case("titlerace_count_negative",
             lambda: titlerace_board((TitleraceRow("probe", -1, 0),)))
        case("titlerace_floor_range",
             lambda: titlerace_board((TitleraceRow("probe", 10, 5),),
                                    titlerace_floor_bp=10001))
