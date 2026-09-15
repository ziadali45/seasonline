"""Training pitch session delivery against plan board."""

from seasonline.training_pitch_sessions import (
    TrainingsessionRow,
    trainingsession_board,
    trainingsession_summary,
)
from tests.factories import board_refusals


def test_trainingsession_rates_binding_and_summary() -> None:
    board = trainingsession_board((
        TrainingsessionRow("north stand", 12, 9),
        TrainingsessionRow("east stand", 10, 12),
        TrainingsessionRow("south stand", 8, 8),
    ))
    assert [line.trainingsession_line_rate_bp
            for line in board.trainingsession_lines] == [7500, 12000, 10000]
    assert [line.trainingsession_line_verdict
            for line in board.trainingsession_lines] == [
        'trainingsession_missed',
        'trainingsession_partial',
        'trainingsession_delivered']
    assert board.trainingsession_binding == "east stand"
    assert board.trainingsession_overall_bp == 9666
    assert board.trainingsession_total_variance == -1
    summary = trainingsession_summary(board)
    assert summary.trainingsession_summary_verdict == "trainingsession_summary_watch"
    assert summary.trainingsession_summary_binding == "east stand"
    assert summary.trainingsession_summary_overall_bp == 9666


def test_trainingsession_refusals() -> None:
    board_refusals("trainingsession", trainingsession_board, TrainingsessionRow)
