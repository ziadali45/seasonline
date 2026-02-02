"""Finals ceremony cue timing against plan board."""

from seasonline.finals_ceremony_cues import CueclockRow, cueclock_board, cueclock_summary
from tests.factories import refusal_batch


def test_cueclock_rates_binding_and_summary() -> None:
    board = cueclock_board((
        CueclockRow("anthem", 4, 4),
        CueclockRow("trophy walk", 6, 9),
        CueclockRow("fireworks", 3, 2),
    ))
    assert [line.cueclock_line_rate_bp for line in board.cueclock_lines] == [10000, 15000, 6666]
    assert [line.cueclock_line_verdict
            for line in board.cueclock_lines] == [
        'cueclock_on_cue',
        'cueclock_drifting',
        'cueclock_early']
    assert board.cueclock_binding == "trophy walk"
    assert board.cueclock_overall_bp == 11538
    assert board.cueclock_total_variance == 2
    summary = cueclock_summary(board)
    assert summary.cueclock_summary_verdict == "cueclock_summary_strong"
    assert summary.cueclock_summary_binding == "trophy walk"
    assert summary.cueclock_summary_overall_bp == 11538


def test_cueclock_refusals() -> None:
    with refusal_batch("cueclock_refusals") as case:
        case("cueclock_no_rows", lambda: cueclock_board(()))
        case("cueclock_count_negative",
             lambda: cueclock_board((CueclockRow("probe", -1, 0),)))
        case("cueclock_floor_range",
             lambda: cueclock_board((CueclockRow("probe", 10, 5),),
                                    cueclock_floor_bp=10001))
