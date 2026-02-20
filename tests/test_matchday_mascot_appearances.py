"""Mascot appearance delivery against plan board."""

from seasonline.matchday_mascot_appearances import (
    MascotcueRow,
    mascotcue_board,
    mascotcue_summary,
)
from tests.factories import refusal_batch


def test_mascotcue_rates_binding_and_summary() -> None:
    board = mascotcue_board((
        MascotcueRow("upper tier", 20, 17),
        MascotcueRow("lower tier", 20, 22),
        MascotcueRow("hospitality tier", 14, 14),
    ))
    assert [line.mascotcue_line_rate_bp
            for line in board.mascotcue_lines] == [8500, 11000, 10000]
    assert [line.mascotcue_line_verdict
            for line in board.mascotcue_lines] == [
        'mascotcue_missed',
        'mascotcue_partial',
        'mascotcue_delivered']
    assert board.mascotcue_binding == "lower tier"
    assert board.mascotcue_overall_bp == 9814
    assert board.mascotcue_total_variance == -1
    summary = mascotcue_summary(board)
    assert summary.mascotcue_summary_verdict == "mascotcue_summary_watch"
    assert summary.mascotcue_summary_binding == "lower tier"
    assert summary.mascotcue_summary_overall_bp == 9814


def test_mascotcue_refusals() -> None:
    with refusal_batch("mascotcue_refusals") as case:
        case("mascotcue_no_rows", lambda: mascotcue_board(()))
        case("mascotcue_count_negative",
             lambda: mascotcue_board((MascotcueRow("probe", -1, 0),)))
        case("mascotcue_floor_range",
             lambda: mascotcue_board((MascotcueRow("probe", 10, 5),),
                                    mascotcue_floor_bp=10001))
