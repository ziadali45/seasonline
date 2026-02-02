"""Finals supporter coach loading by route board."""

from seasonline.finals_transport_load import CoachloadRow, coachload_board, coachload_summary
from tests.factories import refusal_batch


def test_coachload_rates_binding_and_summary() -> None:
    board = coachload_board((
        CoachloadRow("city centre", 50, 46),
        CoachloadRow("airport", 30, 18),
        CoachloadRow("rail station", 40, 38),
    ))
    assert [line.coachload_line_rate_bp for line in board.coachload_lines] == [9200, 6000, 9500]
    assert [line.coachload_line_verdict
            for line in board.coachload_lines] == [
        'coachload_full',
        'coachload_light',
        'coachload_full']
    assert board.coachload_binding == "rail station"
    assert board.coachload_overall_bp == 8500
    assert board.coachload_total_spare == 18
    summary = coachload_summary(board)
    assert summary.coachload_summary_verdict == "coachload_summary_strong"
    assert summary.coachload_summary_binding == "rail station"
    assert summary.coachload_summary_overall_bp == 8500


def test_coachload_refusals() -> None:
    with refusal_batch("coachload_refusals") as case:
        case("coachload_no_rows", lambda: coachload_board(()))
        case("coachload_count_negative",
             lambda: coachload_board((CoachloadRow("probe", -1, 0),)))
        case("coachload_floor_range",
             lambda: coachload_board((CoachloadRow("probe", 10, 5),),
                                    coachload_floor_bp=10001))
