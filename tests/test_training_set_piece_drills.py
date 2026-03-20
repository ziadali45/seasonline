"""Set piece drill completion against plan board."""

from seasonline.training_set_piece_drills import (
    SetpiecedrillRow,
    setpiecedrill_board,
    setpiecedrill_summary,
)
from tests.factories import refusal_batch


def test_setpiecedrill_rates_binding_and_summary() -> None:
    board = setpiecedrill_board((
        SetpiecedrillRow("gate a", 15, 12),
        SetpiecedrillRow("gate b", 10, 12),
        SetpiecedrillRow("gate c", 17, 17),
    ))
    assert [line.setpiecedrill_line_rate_bp
            for line in board.setpiecedrill_lines] == [8000, 12000, 10000]
    assert [line.setpiecedrill_line_verdict
            for line in board.setpiecedrill_lines] == [
        'setpiecedrill_missed',
        'setpiecedrill_partial',
        'setpiecedrill_complete']
    assert board.setpiecedrill_binding == "gate b"
    assert board.setpiecedrill_overall_bp == 9761
    assert board.setpiecedrill_total_variance == -1
    summary = setpiecedrill_summary(board)
    assert summary.setpiecedrill_summary_verdict == "setpiecedrill_summary_watch"
    assert summary.setpiecedrill_summary_binding == "gate b"
    assert summary.setpiecedrill_summary_overall_bp == 9761


def test_setpiecedrill_refusals() -> None:
    with refusal_batch("setpiecedrill_refusals") as case:
        case("setpiecedrill_no_rows", lambda: setpiecedrill_board(()))
        case("setpiecedrill_count_negative",
             lambda: setpiecedrill_board((SetpiecedrillRow("probe", -1, 0),)))
        case("setpiecedrill_floor_range",
             lambda: setpiecedrill_board((SetpiecedrillRow("probe", 10, 5),),
                                    setpiecedrill_floor_bp=10001))
