"""Finals pitch recovery by zone board."""

from seasonline.finals_pitch_recovery import TurfrecoverRow, turfrecover_board, turfrecover_summary
from tests.factories import refusal_batch


def test_turfrecover_rates_binding_and_summary() -> None:
    board = turfrecover_board((
        TurfrecoverRow("centre circle", 100, 92),
        TurfrecoverRow("goal mouths", 100, 78),
        TurfrecoverRow("touchlines", 100, 95),
    ))
    assert [line.turfrecover_line_rate_bp for line in board.turfrecover_lines] == [9200, 7800, 9500]
    assert [line.turfrecover_line_verdict
            for line in board.turfrecover_lines] == [
        'turfrecover_ready',
        'turfrecover_patchy',
        'turfrecover_ready']
    assert board.turfrecover_binding == "goal mouths"
    assert board.turfrecover_overall_bp == 8833
    assert board.turfrecover_total_failed == 35
    summary = turfrecover_summary(board)
    assert summary.turfrecover_summary_verdict == "turfrecover_summary_watch"
    assert summary.turfrecover_summary_binding == "goal mouths"
    assert summary.turfrecover_summary_overall_bp == 8833


def test_turfrecover_refusals() -> None:
    with refusal_batch("turfrecover_refusals") as case:
        case("turfrecover_no_rows", lambda: turfrecover_board(()))
        case("turfrecover_count_negative",
             lambda: turfrecover_board((TurfrecoverRow("probe", -1, 0),)))
        case("turfrecover_floor_range",
             lambda: turfrecover_board((TurfrecoverRow("probe", 10, 5),),
                                    turfrecover_floor_bp=10001))
