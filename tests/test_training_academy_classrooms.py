"""Academy classroom provision against plan board."""

from seasonline.training_academy_classrooms import (
    ClassroomcoverRow,
    classroomcover_board,
    classroomcover_summary,
)
from tests.factories import refusal_batch


def test_classroomcover_rates_binding_and_summary() -> None:
    board = classroomcover_board((
        ClassroomcoverRow("matchday one", 29, 26),
        ClassroomcoverRow("matchday two", 20, 22),
        ClassroomcoverRow("matchday three", 11, 11),
    ))
    assert [line.classroomcover_line_rate_bp
            for line in board.classroomcover_lines] == [8965, 11000, 10000]
    assert [line.classroomcover_line_verdict
            for line in board.classroomcover_lines] == [
        'classroomcover_shut',
        'classroomcover_short',
        'classroomcover_open']
    assert board.classroomcover_binding == "matchday two"
    assert board.classroomcover_overall_bp == 9833
    assert board.classroomcover_total_variance == -1
    summary = classroomcover_summary(board)
    assert summary.classroomcover_summary_verdict == "classroomcover_summary_watch"
    assert summary.classroomcover_summary_binding == "matchday two"
    assert summary.classroomcover_summary_overall_bp == 9833


def test_classroomcover_refusals() -> None:
    with refusal_batch("classroomcover_refusals") as case:
        case("classroomcover_no_rows", lambda: classroomcover_board(()))
        case("classroomcover_count_negative",
             lambda: classroomcover_board((ClassroomcoverRow("probe", -1, 0),)))
        case("classroomcover_floor_range",
             lambda: classroomcover_board((ClassroomcoverRow("probe", 10, 5),),
                                    classroomcover_floor_bp=10001))
