"""Transfer fee amortisation cover by cohort board."""

from seasonline.finance_transfer_amortisation import (
    AmortcoverRow,
    amortcover_board,
    amortcover_summary,
)
from tests.factories import refusal_batch


def test_amortcover_rates_binding_and_summary() -> None:
    board = amortcover_board((
        AmortcoverRow("summer cohort", 6000000, 4500000),
        AmortcoverRow("winter cohort", 2400000, 1500000),
        AmortcoverRow("academy cohort", 900000, 810000),
    ))
    assert [line.amortcover_line_rate_bp
            for line in board.amortcover_lines] == [7500, 6250, 9000]
    assert [line.amortcover_line_verdict
            for line in board.amortcover_lines] == [
        'amortcover_even',
        'amortcover_backloaded',
        'amortcover_even']
    assert board.amortcover_binding == "summer cohort"
    assert board.amortcover_overall_bp == 7322
    assert board.amortcover_total_gap_cents == 2490000
    summary = amortcover_summary(board)
    assert summary.amortcover_summary_verdict == "amortcover_summary_watch"
    assert summary.amortcover_summary_binding == "summer cohort"
    assert summary.amortcover_summary_overall_bp == 7322


def test_amortcover_refusals() -> None:
    with refusal_batch("amortcover_refusals") as case:
        case("amortcover_no_rows", lambda: amortcover_board(()))
        case("amortcover_count_negative",
             lambda: amortcover_board((AmortcoverRow("probe", -1, 0),)))
        case("amortcover_floor_range",
             lambda: amortcover_board((AmortcoverRow("probe", 10, 5),),
                                    amortcover_floor_bp=10001))
