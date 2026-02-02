"""Broadcast studio readiness by position board."""

from seasonline.broadcast_studio_readiness import (
    StudiofitRow,
    studiofit_board,
    studiofit_summary,
)
from tests.factories import refusal_batch


def test_studiofit_rates_binding_and_summary() -> None:
    board = studiofit_board((
        StudiofitRow("presenter desk", 6, 6),
        StudiofitRow("analysis wall", 4, 3),
        StudiofitRow("interview corner", 5, 5),
    ))
    assert [line.studiofit_line_rate_bp
            for line in board.studiofit_lines] == [10000, 7500, 10000]
    assert [line.studiofit_line_verdict
            for line in board.studiofit_lines] == [
        'studiofit_ready',
        'studiofit_partial',
        'studiofit_ready']
    assert board.studiofit_binding == "presenter desk"
    assert board.studiofit_overall_bp == 9333
    assert board.studiofit_total_spare == 1
    summary = studiofit_summary(board)
    assert summary.studiofit_summary_verdict == "studiofit_summary_strong"
    assert summary.studiofit_summary_binding == "presenter desk"
    assert summary.studiofit_summary_overall_bp == 9333


def test_studiofit_refusals() -> None:
    with refusal_batch("studiofit_refusals") as case:
        case("studiofit_no_rows", lambda: studiofit_board(()))
        case("studiofit_count_negative",
             lambda: studiofit_board((StudiofitRow("probe", -1, 0),)))
        case("studiofit_floor_range",
             lambda: studiofit_board((StudiofitRow("probe", 10, 5),),
                                    studiofit_floor_bp=10001))
