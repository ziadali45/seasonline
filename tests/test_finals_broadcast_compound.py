"""Finals broadcast compound space fit board."""

from seasonline.finals_broadcast_compound import (
    CompoundfitRow,
    compoundfit_board,
    compoundfit_summary,
)
from tests.factories import refusal_batch


def test_compoundfit_rates_binding_and_summary() -> None:
    board = compoundfit_board((
        CompoundfitRow("truck bays", 24, 22),
        CompoundfitRow("cabin rows", 40, 30),
        CompoundfitRow("cable runs", 60, 57),
    ))
    assert [line.compoundfit_line_rate_bp for line in board.compoundfit_lines] == [9166, 7500, 9500]
    assert [line.compoundfit_line_verdict
            for line in board.compoundfit_lines] == [
        'compoundfit_fitted',
        'compoundfit_cramped',
        'compoundfit_fitted']
    assert board.compoundfit_binding == "cable runs"
    assert board.compoundfit_overall_bp == 8790
    assert board.compoundfit_total_spare == 15
    summary = compoundfit_summary(board)
    assert summary.compoundfit_summary_verdict == "compoundfit_summary_strong"
    assert summary.compoundfit_summary_binding == "cable runs"
    assert summary.compoundfit_summary_overall_bp == 8790


def test_compoundfit_refusals() -> None:
    with refusal_batch("compoundfit_refusals") as case:
        case("compoundfit_no_rows", lambda: compoundfit_board(()))
        case("compoundfit_count_negative",
             lambda: compoundfit_board((CompoundfitRow("probe", -1, 0),)))
        case("compoundfit_floor_range",
             lambda: compoundfit_board((CompoundfitRow("probe", 10, 5),),
                                    compoundfit_floor_bp=10001))
