"""Trialist review completion against plan board."""

from seasonline.scouting_trialist_reviews import (
    TrialreviewRow,
    trialreview_board,
    trialreview_summary,
)
from tests.factories import refusal_batch


def test_trialreview_rates_binding_and_summary() -> None:
    board = trialreview_board((
        TrialreviewRow("home end", 25, 22),
        TrialreviewRow("away end", 15, 17),
        TrialreviewRow("main stand", 17, 17),
    ))
    assert [line.trialreview_line_rate_bp
            for line in board.trialreview_lines] == [8800, 11333, 10000]
    assert [line.trialreview_line_verdict
            for line in board.trialreview_lines] == [
        'trialreview_missed',
        'trialreview_partial',
        'trialreview_held']
    assert board.trialreview_binding == "away end"
    assert board.trialreview_overall_bp == 9824
    assert board.trialreview_total_variance == -1
    summary = trialreview_summary(board)
    assert summary.trialreview_summary_verdict == "trialreview_summary_watch"
    assert summary.trialreview_summary_binding == "away end"
    assert summary.trialreview_summary_overall_bp == 9824


def test_trialreview_refusals() -> None:
    with refusal_batch("trialreview_refusals") as case:
        case("trialreview_no_rows", lambda: trialreview_board(()))
        case("trialreview_count_negative",
             lambda: trialreview_board((TrialreviewRow("probe", -1, 0),)))
        case("trialreview_floor_range",
             lambda: trialreview_board((TrialreviewRow("probe", 10, 5),),
                                    trialreview_floor_bp=10001))
