"""Gym slot utilisation against plan board."""

from seasonline.training_gym_slots import (
    GymslotRow,
    gymslot_board,
    gymslot_summary,
)
from tests.factories import refusal_batch


def test_gymslot_rates_binding_and_summary() -> None:
    board = gymslot_board((
        GymslotRow("home end", 19, 16),
        GymslotRow("away end", 15, 17),
        GymslotRow("main stand", 11, 11),
    ))
    assert [line.gymslot_line_rate_bp
            for line in board.gymslot_lines] == [8421, 11333, 10000]
    assert [line.gymslot_line_verdict
            for line in board.gymslot_lines] == [
        'gymslot_unused',
        'gymslot_partial',
        'gymslot_used']
    assert board.gymslot_binding == "away end"
    assert board.gymslot_overall_bp == 9777
    assert board.gymslot_total_variance == -1
    summary = gymslot_summary(board)
    assert summary.gymslot_summary_verdict == "gymslot_summary_watch"
    assert summary.gymslot_summary_binding == "away end"
    assert summary.gymslot_summary_overall_bp == 9777


def test_gymslot_refusals() -> None:
    with refusal_batch("gymslot_refusals") as case:
        case("gymslot_no_rows", lambda: gymslot_board(()))
        case("gymslot_count_negative",
             lambda: gymslot_board((GymslotRow("probe", -1, 0),)))
        case("gymslot_floor_range",
             lambda: gymslot_board((GymslotRow("probe", 10, 5),),
                                    gymslot_floor_bp=10001))
