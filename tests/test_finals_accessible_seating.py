"""Finals accessible seating fill by stand board."""

from seasonline.finals_accessible_seating import (
    AccessfillRow,
    accessfill_board,
    accessfill_summary,
)
from tests.factories import refusal_batch


def test_accessfill_rates_binding_and_summary() -> None:
    board = accessfill_board((
        AccessfillRow("main stand", 200, 185),
        AccessfillRow("south stand", 150, 105),
        AccessfillRow("family stand", 100, 92),
    ))
    assert [line.accessfill_line_rate_bp
            for line in board.accessfill_lines] == [9250, 7000, 9200]
    assert [line.accessfill_line_verdict
            for line in board.accessfill_lines] == [
        'accessfill_full',
        'accessfill_quiet',
        'accessfill_full']
    assert board.accessfill_binding == "main stand"
    assert board.accessfill_overall_bp == 8488
    assert board.accessfill_total_spare == 68
    summary = accessfill_summary(board)
    assert summary.accessfill_summary_verdict == "accessfill_summary_strong"
    assert summary.accessfill_summary_binding == "main stand"
    assert summary.accessfill_summary_overall_bp == 8488


def test_accessfill_refusals() -> None:
    with refusal_batch("accessfill_refusals") as case:
        case("accessfill_no_rows", lambda: accessfill_board(()))
        case("accessfill_count_negative",
             lambda: accessfill_board((AccessfillRow("probe", -1, 0),)))
        case("accessfill_floor_range",
             lambda: accessfill_board((AccessfillRow("probe", 10, 5),),
                                    accessfill_floor_bp=10001))
