"""Safeguarding training cover by staff group board."""

from seasonline.safeguarding_training_cover import (
    TrainingcoverRow,
    trainingcover_board,
    trainingcover_summary,
)
from tests.factories import refusal_batch


def test_trainingcover_rates_binding_and_summary() -> None:
    board = trainingcover_board((
        TrainingcoverRow("coaches", 120, 117),
        TrainingcoverRow("stewards", 300, 270),
        TrainingcoverRow("volunteers", 200, 196),
    ))
    assert [line.trainingcover_line_rate_bp
            for line in board.trainingcover_lines] == [9750, 9000, 9800]
    assert [line.trainingcover_line_verdict
            for line in board.trainingcover_lines] == [
        'trainingcover_complete',
        'trainingcover_gaps',
        'trainingcover_complete']
    assert board.trainingcover_binding == "stewards"
    assert board.trainingcover_overall_bp == 9403
    assert board.trainingcover_total_failed == 37
    summary = trainingcover_summary(board)
    assert summary.trainingcover_summary_verdict == "trainingcover_summary_watch"
    assert summary.trainingcover_summary_binding == "stewards"
    assert summary.trainingcover_summary_overall_bp == 9403


def test_trainingcover_refusals() -> None:
    with refusal_batch("trainingcover_refusals") as case:
        case("trainingcover_no_rows", lambda: trainingcover_board(()))
        case("trainingcover_count_negative",
             lambda: trainingcover_board((TrainingcoverRow("probe", -1, 0),)))
        case("trainingcover_floor_range",
             lambda: trainingcover_board((TrainingcoverRow("probe", 10, 5),),
                                    trainingcover_floor_bp=10001))
