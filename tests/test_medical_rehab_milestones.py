"""Rehabilitation milestone completion against plan board."""

from seasonline.medical_rehab_milestones import (
    RehabmilestoneRow,
    rehabmilestone_board,
    rehabmilestone_summary,
)
from tests.factories import refusal_batch


def test_rehabmilestone_rates_binding_and_summary() -> None:
    board = rehabmilestone_board((
        RehabmilestoneRow("gate a", 15, 12),
        RehabmilestoneRow("gate b", 10, 12),
        RehabmilestoneRow("gate c", 11, 11),
    ))
    assert [line.rehabmilestone_line_rate_bp
            for line in board.rehabmilestone_lines] == [8000, 12000, 10000]
    assert [line.rehabmilestone_line_verdict
            for line in board.rehabmilestone_lines] == [
        'rehabmilestone_missed',
        'rehabmilestone_partial',
        'rehabmilestone_met']
    assert board.rehabmilestone_binding == "gate b"
    assert board.rehabmilestone_overall_bp == 9722
    assert board.rehabmilestone_total_variance == -1
    summary = rehabmilestone_summary(board)
    assert summary.rehabmilestone_summary_verdict == "rehabmilestone_summary_watch"
    assert summary.rehabmilestone_summary_binding == "gate b"
    assert summary.rehabmilestone_summary_overall_bp == 9722


def test_rehabmilestone_refusals() -> None:
    with refusal_batch("rehabmilestone_refusals") as case:
        case("rehabmilestone_no_rows", lambda: rehabmilestone_board(()))
        case("rehabmilestone_count_negative",
             lambda: rehabmilestone_board((RehabmilestoneRow("probe", -1, 0),)))
        case("rehabmilestone_floor_range",
             lambda: rehabmilestone_board((RehabmilestoneRow("probe", 10, 5),),
                                    rehabmilestone_floor_bp=10001))
