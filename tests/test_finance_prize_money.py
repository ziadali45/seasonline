"""Prize money cover against published fund board."""

from seasonline.finance_prize_money import (
    PrizecoverRow,
    prizecover_board,
    prizecover_summary,
)
from tests.factories import refusal_batch


def test_prizecover_rates_binding_and_summary() -> None:
    board = prizecover_board((
        PrizecoverRow("league fund", 5000000, 5000000),
        PrizecoverRow("cup fund", 2000000, 1800000),
        PrizecoverRow("youth fund", 800000, 760000),
    ))
    assert [line.prizecover_line_rate_bp
            for line in board.prizecover_lines] == [10000, 9000, 9500]
    assert [line.prizecover_line_verdict
            for line in board.prizecover_lines] == [
        'prizecover_funded',
        'prizecover_partial',
        'prizecover_funded']
    assert board.prizecover_binding == "cup fund"
    assert board.prizecover_overall_bp == 9692
    assert board.prizecover_total_gap_cents == 240000
    summary = prizecover_summary(board)
    assert summary.prizecover_summary_verdict == "prizecover_summary_strong"
    assert summary.prizecover_summary_binding == "cup fund"
    assert summary.prizecover_summary_overall_bp == 9692


def test_prizecover_refusals() -> None:
    with refusal_batch("prizecover_refusals") as case:
        case("prizecover_no_rows", lambda: prizecover_board(()))
        case("prizecover_count_negative",
             lambda: prizecover_board((PrizecoverRow("probe", -1, 0),)))
        case("prizecover_floor_range",
             lambda: prizecover_board((PrizecoverRow("probe", 10, 5),),
                                    prizecover_floor_bp=10001))
