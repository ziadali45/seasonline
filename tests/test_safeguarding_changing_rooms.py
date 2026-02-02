"""Changing room supervision cover by venue board."""

from seasonline.safeguarding_changing_rooms import (
    ChangingcoverRow,
    changingcover_board,
    changingcover_summary,
)
from tests.factories import refusal_batch


def test_changingcover_rates_binding_and_summary() -> None:
    board = changingcover_board((
        ChangingcoverRow("main stadium", 30, 30),
        ChangingcoverRow("training ground", 50, 44),
        ChangingcoverRow("academy", 40, 39),
    ))
    assert [line.changingcover_line_rate_bp
            for line in board.changingcover_lines] == [10000, 8800, 9750]
    assert [line.changingcover_line_verdict
            for line in board.changingcover_lines] == [
        'changingcover_watched',
        'changingcover_gaps',
        'changingcover_watched']
    assert board.changingcover_binding == "main stadium"
    assert board.changingcover_overall_bp == 9416
    assert board.changingcover_total_spare == 7
    summary = changingcover_summary(board)
    assert summary.changingcover_summary_verdict == "changingcover_summary_watch"
    assert summary.changingcover_summary_binding == "main stadium"
    assert summary.changingcover_summary_overall_bp == 9416


def test_changingcover_refusals() -> None:
    with refusal_batch("changingcover_refusals") as case:
        case("changingcover_no_rows", lambda: changingcover_board(()))
        case("changingcover_count_negative",
             lambda: changingcover_board((ChangingcoverRow("probe", -1, 0),)))
        case("changingcover_floor_range",
             lambda: changingcover_board((ChangingcoverRow("probe", 10, 5),),
                                    changingcover_floor_bp=10001))
