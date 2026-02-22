"""Pitch inspection completion against plan board."""

from seasonline.matchday_pitch_inspections import (
    PitchcheckRow,
    pitchcheck_board,
    pitchcheck_summary,
)
from tests.factories import refusal_batch


def test_pitchcheck_rates_binding_and_summary() -> None:
    board = pitchcheck_board((
        PitchcheckRow("first team", 16, 13),
        PitchcheckRow("reserve team", 15, 17),
        PitchcheckRow("academy team", 8, 8),
    ))
    assert [line.pitchcheck_line_rate_bp
            for line in board.pitchcheck_lines] == [8125, 11333, 10000]
    assert [line.pitchcheck_line_verdict
            for line in board.pitchcheck_lines] == [
        'pitchcheck_missed',
        'pitchcheck_partial',
        'pitchcheck_held']
    assert board.pitchcheck_binding == "reserve team"
    assert board.pitchcheck_overall_bp == 9743
    assert board.pitchcheck_total_variance == -1
    summary = pitchcheck_summary(board)
    assert summary.pitchcheck_summary_verdict == "pitchcheck_summary_watch"
    assert summary.pitchcheck_summary_binding == "reserve team"
    assert summary.pitchcheck_summary_overall_bp == 9743


def test_pitchcheck_refusals() -> None:
    with refusal_batch("pitchcheck_refusals") as case:
        case("pitchcheck_no_rows", lambda: pitchcheck_board(()))
        case("pitchcheck_count_negative",
             lambda: pitchcheck_board((PitchcheckRow("probe", -1, 0),)))
        case("pitchcheck_floor_range",
             lambda: pitchcheck_board((PitchcheckRow("probe", 10, 5),),
                                    pitchcheck_floor_bp=10001))
