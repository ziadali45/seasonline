"""Finals programme sales against print run board."""

from seasonline.finals_programme_sales import (
    ProgrammesellRow,
    programmesell_board,
    programmesell_summary,
)
from tests.factories import refusal_batch


def test_programmesell_rates_binding_and_summary() -> None:
    board = programmesell_board((
        ProgrammesellRow("stadium kiosks", 20000, 18000),
        ProgrammesellRow("fan zone", 8000, 5600),
        ProgrammesellRow("hospitality", 3000, 2900),
    ))
    assert [line.programmesell_line_rate_bp
            for line in board.programmesell_lines] == [9000, 7000, 9666]
    assert [line.programmesell_line_verdict
            for line in board.programmesell_lines] == [
        'programmesell_selling',
        'programmesell_slow',
        'programmesell_selling']
    assert board.programmesell_binding == "hospitality"
    assert board.programmesell_overall_bp == 8548
    assert board.programmesell_total_spare == 4500
    summary = programmesell_summary(board)
    assert summary.programmesell_summary_verdict == "programmesell_summary_strong"
    assert summary.programmesell_summary_binding == "hospitality"
    assert summary.programmesell_summary_overall_bp == 8548


def test_programmesell_refusals() -> None:
    with refusal_batch("programmesell_refusals") as case:
        case("programmesell_no_rows", lambda: programmesell_board(()))
        case("programmesell_count_negative",
             lambda: programmesell_board((ProgrammesellRow("probe", -1, 0),)))
        case("programmesell_floor_range",
             lambda: programmesell_board((ProgrammesellRow("probe", 10, 5),),
                                    programmesell_floor_bp=10001))
