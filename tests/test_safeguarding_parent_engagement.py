"""Parent engagement reach by age group board."""

from seasonline.safeguarding_parent_engagement import (
    ParentreachRow,
    parentreach_board,
    parentreach_summary,
)
from tests.factories import refusal_batch


def test_parentreach_rates_binding_and_summary() -> None:
    board = parentreach_board((
        ParentreachRow("under twelve", 300, 240),
        ParentreachRow("under sixteen", 260, 156),
        ParentreachRow("under eighteen", 180, 144),
    ))
    assert [line.parentreach_line_rate_bp
            for line in board.parentreach_lines] == [8000, 6000, 8000]
    assert [line.parentreach_line_verdict
            for line in board.parentreach_lines] == [
        'parentreach_engaged',
        'parentreach_partial',
        'parentreach_engaged']
    assert board.parentreach_binding == "under sixteen"
    assert board.parentreach_overall_bp == 7297
    assert board.parentreach_total_failed == 200
    summary = parentreach_summary(board)
    assert summary.parentreach_summary_verdict == "parentreach_summary_strong"
    assert summary.parentreach_summary_binding == "under sixteen"
    assert summary.parentreach_summary_overall_bp == 7297


def test_parentreach_refusals() -> None:
    with refusal_batch("parentreach_refusals") as case:
        case("parentreach_no_rows", lambda: parentreach_board(()))
        case("parentreach_count_negative",
             lambda: parentreach_board((ParentreachRow("probe", -1, 0),)))
        case("parentreach_floor_range",
             lambda: parentreach_board((ParentreachRow("probe", 10, 5),),
                                    parentreach_floor_bp=10001))
