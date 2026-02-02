"""Broadcast studio power reserve against load board."""

from seasonline.broadcast_studio_power import (
    StudiopowerRow,
    studiopower_board,
    studiopower_summary,
)
from tests.factories import refusal_batch


def test_studiopower_rates_binding_and_summary() -> None:
    board = studiopower_board((
        StudiopowerRow("studio lighting", 300000, 285000),
        StudiopowerRow("gallery systems", 200000, 170000),
        StudiopowerRow("transmission", 250000, 240000),
    ))
    assert [line.studiopower_line_rate_bp
            for line in board.studiopower_lines] == [9500, 8500, 9600]
    assert [line.studiopower_line_verdict
            for line in board.studiopower_lines] == [
        'studiopower_reserved',
        'studiopower_tight',
        'studiopower_reserved']
    assert board.studiopower_binding == "gallery systems"
    assert board.studiopower_overall_bp == 9266
    assert board.studiopower_total_gap_cents == 55000
    summary = studiopower_summary(board)
    assert summary.studiopower_summary_verdict == "studiopower_summary_strong"
    assert summary.studiopower_summary_binding == "gallery systems"
    assert summary.studiopower_summary_overall_bp == 9266


def test_studiopower_refusals() -> None:
    with refusal_batch("studiopower_refusals") as case:
        case("studiopower_no_rows", lambda: studiopower_board(()))
        case("studiopower_count_negative",
             lambda: studiopower_board((StudiopowerRow("probe", -1, 0),)))
        case("studiopower_floor_range",
             lambda: studiopower_board((StudiopowerRow("probe", 10, 5),),
                                    studiopower_floor_bp=10001))
