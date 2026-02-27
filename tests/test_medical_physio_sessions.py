"""Physio session delivery against plan board."""

from seasonline.medical_physio_sessions import (
    PhysiosessionRow,
    physiosession_board,
    physiosession_summary,
)
from tests.factories import refusal_batch


def test_physiosession_rates_binding_and_summary() -> None:
    board = physiosession_board((
        PhysiosessionRow("upper tier", 26, 23),
        PhysiosessionRow("lower tier", 20, 22),
        PhysiosessionRow("hospitality tier", 8, 8),
    ))
    assert [line.physiosession_line_rate_bp
            for line in board.physiosession_lines] == [8846, 11000, 10000]
    assert [line.physiosession_line_verdict
            for line in board.physiosession_lines] == [
        'physiosession_missed',
        'physiosession_partial',
        'physiosession_delivered']
    assert board.physiosession_binding == "lower tier"
    assert board.physiosession_overall_bp == 9814
    assert board.physiosession_total_variance == -1
    summary = physiosession_summary(board)
    assert summary.physiosession_summary_verdict == "physiosession_summary_watch"
    assert summary.physiosession_summary_binding == "lower tier"
    assert summary.physiosession_summary_overall_bp == 9814


def test_physiosession_refusals() -> None:
    with refusal_batch("physiosession_refusals") as case:
        case("physiosession_no_rows", lambda: physiosession_board(()))
        case("physiosession_count_negative",
             lambda: physiosession_board((PhysiosessionRow("probe", -1, 0),)))
        case("physiosession_floor_range",
             lambda: physiosession_board((PhysiosessionRow("probe", 10, 5),),
                                    physiosession_floor_bp=10001))
