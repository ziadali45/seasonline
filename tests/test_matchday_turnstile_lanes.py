"""Turnstile lane openings against plan board."""

from seasonline.matchday_turnstile_lanes import (
    TurnstilelaneRow,
    turnstilelane_board,
    turnstilelane_summary,
)
from tests.factories import refusal_batch


def test_turnstilelane_rates_binding_and_summary() -> None:
    board = turnstilelane_board((
        TurnstilelaneRow("north stand", 12, 9),
        TurnstilelaneRow("east stand", 10, 12),
        TurnstilelaneRow("south stand", 8, 8),
    ))
    assert [line.turnstilelane_line_rate_bp
            for line in board.turnstilelane_lines] == [7500, 12000, 10000]
    assert [line.turnstilelane_line_verdict
            for line in board.turnstilelane_lines] == [
        'turnstilelane_shut',
        'turnstilelane_short',
        'turnstilelane_open']
    assert board.turnstilelane_binding == "east stand"
    assert board.turnstilelane_overall_bp == 9666
    assert board.turnstilelane_total_variance == -1
    summary = turnstilelane_summary(board)
    assert summary.turnstilelane_summary_verdict == "turnstilelane_summary_watch"
    assert summary.turnstilelane_summary_binding == "east stand"
    assert summary.turnstilelane_summary_overall_bp == 9666


def test_turnstilelane_refusals() -> None:
    with refusal_batch("turnstilelane_refusals") as case:
        case("turnstilelane_no_rows", lambda: turnstilelane_board(()))
        case("turnstilelane_count_negative",
             lambda: turnstilelane_board((TurnstilelaneRow("probe", -1, 0),)))
        case("turnstilelane_floor_range",
             lambda: turnstilelane_board((TurnstilelaneRow("probe", 10, 5),),
                                    turnstilelane_floor_bp=10001))
