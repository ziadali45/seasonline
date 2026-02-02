"""Stadium move completion by project phase board."""

from seasonline.history_stadium_moves import (
    GroundmoveRow,
    groundmove_board,
    groundmove_summary,
)
from tests.factories import refusal_batch


def test_groundmove_rates_binding_and_summary() -> None:
    board = groundmove_board((
        GroundmoveRow("planning", 20, 19),
        GroundmoveRow("construction", 30, 24),
        GroundmoveRow("fit out", 25, 16),
    ))
    assert [line.groundmove_line_rate_bp
            for line in board.groundmove_lines] == [9500, 8000, 6400]
    assert [line.groundmove_line_verdict
            for line in board.groundmove_lines] == [
        'groundmove_moving',
        'groundmove_moving',
        'groundmove_dragging']
    assert board.groundmove_binding == "fit out"
    assert board.groundmove_overall_bp == 8000
    assert board.groundmove_total_shortfall == 16
    summary = groundmove_summary(board)
    assert summary.groundmove_summary_verdict == "groundmove_summary_strong"
    assert summary.groundmove_summary_binding == "fit out"
    assert summary.groundmove_summary_overall_bp == 8000


def test_groundmove_refusals() -> None:
    with refusal_batch("groundmove_refusals") as case:
        case("groundmove_no_rows", lambda: groundmove_board(()))
        case("groundmove_count_negative",
             lambda: groundmove_board((GroundmoveRow("probe", -1, 0),)))
        case("groundmove_floor_range",
             lambda: groundmove_board((GroundmoveRow("probe", 10, 5),),
                                    groundmove_floor_bp=10001))
