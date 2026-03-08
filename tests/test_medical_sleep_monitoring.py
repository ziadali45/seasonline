"""Sleep monitoring returns against plan board."""

from seasonline.medical_sleep_monitoring import (
    SleepcheckRow,
    sleepcheck_board,
    sleepcheck_summary,
)
from tests.factories import refusal_batch


def test_sleepcheck_rates_binding_and_summary() -> None:
    board = sleepcheck_board((
        SleepcheckRow("gate a", 21, 18),
        SleepcheckRow("gate b", 10, 12),
        SleepcheckRow("gate c", 17, 17),
    ))
    assert [line.sleepcheck_line_rate_bp
            for line in board.sleepcheck_lines] == [8571, 12000, 10000]
    assert [line.sleepcheck_line_verdict
            for line in board.sleepcheck_lines] == [
        'sleepcheck_missing',
        'sleepcheck_partial',
        'sleepcheck_received']
    assert board.sleepcheck_binding == "gate b"
    assert board.sleepcheck_overall_bp == 9791
    assert board.sleepcheck_total_variance == -1
    summary = sleepcheck_summary(board)
    assert summary.sleepcheck_summary_verdict == "sleepcheck_summary_watch"
    assert summary.sleepcheck_summary_binding == "gate b"
    assert summary.sleepcheck_summary_overall_bp == 9791


def test_sleepcheck_refusals() -> None:
    with refusal_batch("sleepcheck_refusals") as case:
        case("sleepcheck_no_rows", lambda: sleepcheck_board(()))
        case("sleepcheck_count_negative",
             lambda: sleepcheck_board((SleepcheckRow("probe", -1, 0),)))
        case("sleepcheck_floor_range",
             lambda: sleepcheck_board((SleepcheckRow("probe", 10, 5),),
                                    sleepcheck_floor_bp=10001))
