"""Trophy presentation timing against plan board."""

from seasonline.finals_trophy_presentation import (
    PresentationclockRow,
    presentationclock_board,
    presentationclock_summary,
)
from tests.factories import refusal_batch


def test_presentationclock_rates_binding_and_summary() -> None:
    board = presentationclock_board((
        PresentationclockRow("podium build", 20, 18),
        PresentationclockRow("medal ceremony", 15, 18),
        PresentationclockRow("cup lift", 5, 5),
    ))
    assert [line.presentationclock_line_rate_bp
            for line in board.presentationclock_lines] == [9000, 12000, 10000]
    assert [line.presentationclock_line_verdict
            for line in board.presentationclock_lines] == [
        'presentationclock_early',
        'presentationclock_late',
        'presentationclock_ready']
    assert board.presentationclock_binding == "medal ceremony"
    assert board.presentationclock_overall_bp == 10250
    assert board.presentationclock_total_variance == 1
    summary = presentationclock_summary(board)
    assert summary.presentationclock_summary_verdict == "presentationclock_summary_strong"
    assert summary.presentationclock_summary_binding == "medal ceremony"
    assert summary.presentationclock_summary_overall_bp == 10250


def test_presentationclock_refusals() -> None:
    with refusal_batch("presentationclock_refusals") as case:
        case("presentationclock_no_rows", lambda: presentationclock_board(()))
        case("presentationclock_count_negative",
             lambda: presentationclock_board((PresentationclockRow("probe", -1, 0),)))
        case("presentationclock_floor_range",
             lambda: presentationclock_board((PresentationclockRow("probe", 10, 5),),
                                    presentationclock_floor_bp=10001))
