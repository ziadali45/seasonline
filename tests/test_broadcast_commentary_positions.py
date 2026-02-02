"""Broadcast commentary booth fit by gantry board."""

from seasonline.broadcast_commentary_positions import (
    BoothfitRow,
    boothfit_board,
    boothfit_summary,
)
from tests.factories import refusal_batch


def test_boothfit_rates_binding_and_summary() -> None:
    board = boothfit_board((
        BoothfitRow("main gantry", 12, 11),
        BoothfitRow("reverse gantry", 6, 5),
        BoothfitRow("pitch side", 8, 8),
    ))
    assert [line.boothfit_line_rate_bp
            for line in board.boothfit_lines] == [9166, 8333, 10000]
    assert [line.boothfit_line_verdict
            for line in board.boothfit_lines] == [
        'boothfit_fitted',
        'boothfit_cramped',
        'boothfit_fitted']
    assert board.boothfit_binding == "pitch side"
    assert board.boothfit_overall_bp == 9230
    assert board.boothfit_total_spare == 2
    summary = boothfit_summary(board)
    assert summary.boothfit_summary_verdict == "boothfit_summary_strong"
    assert summary.boothfit_summary_binding == "pitch side"
    assert summary.boothfit_summary_overall_bp == 9230


def test_boothfit_refusals() -> None:
    with refusal_batch("boothfit_refusals") as case:
        case("boothfit_no_rows", lambda: boothfit_board(()))
        case("boothfit_count_negative",
             lambda: boothfit_board((BoothfitRow("probe", -1, 0),)))
        case("boothfit_floor_range",
             lambda: boothfit_board((BoothfitRow("probe", 10, 5),),
                                    boothfit_floor_bp=10001))
