"""Promoted club survival by decade board."""

from seasonline.history_promotion_survival import (
    SurvivalrateRow,
    survivalrate_board,
    survivalrate_summary,
)
from tests.factories import refusal_batch


def test_survivalrate_rates_binding_and_summary() -> None:
    board = survivalrate_board((
        SurvivalrateRow("nineties", 30, 12),
        SurvivalrateRow("two thousands", 30, 18),
        SurvivalrateRow("twenty tens", 30, 21),
    ))
    assert [line.survivalrate_line_rate_bp
            for line in board.survivalrate_lines] == [4000, 6000, 7000]
    assert [line.survivalrate_line_verdict
            for line in board.survivalrate_lines] == [
        'survivalrate_fragile',
        'survivalrate_established',
        'survivalrate_established']
    assert board.survivalrate_binding == "nineties"
    assert board.survivalrate_overall_bp == 7000
    assert board.survivalrate_total_shortfall == 39
    summary = survivalrate_summary(board)
    assert summary.survivalrate_summary_verdict == "survivalrate_summary_strong"
    assert summary.survivalrate_summary_binding == "nineties"
    assert summary.survivalrate_summary_overall_bp == 7000


def test_survivalrate_refusals() -> None:
    with refusal_batch("survivalrate_refusals") as case:
        case("survivalrate_no_rows", lambda: survivalrate_board(()))
        case("survivalrate_count_negative",
             lambda: survivalrate_board((SurvivalrateRow("probe", -1, 0),)))
        case("survivalrate_floor_range",
             lambda: survivalrate_board((SurvivalrateRow("probe", 10, 5),),
                                    survivalrate_floor_bp=10001))
