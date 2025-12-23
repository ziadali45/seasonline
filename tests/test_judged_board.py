"""Judged-board core: floor, plan, binding and overall modes."""

from seasonline.judged_board import judge_board, summary_verdict
from tests.factories import refusal_batch

VERDICTS = ("probe_empty", "probe_below", "probe_ok")


def test_floor_board_rates_binding_and_total() -> None:
    board = judge_board((("alpha", 200, 190), ("beta", 100, 60),
                         ("gamma", 0, 0)),
                        floor_bp=9000, verdicts=VERDICTS, prefix="probe")
    assert [line.judged_rate_bp for line in board.judged_lines] == [
        9500, 6000, 0]
    assert [line.judged_verdict for line in board.judged_lines] == [
        "probe_ok", "probe_below", "probe_empty"]
    assert board.judged_binding == "beta"
    assert board.judged_overall_bp == 8333
    assert board.judged_total_diff == 50


def test_binding_by_rate_names_fullest_row() -> None:
    board = judge_board((("alpha", 1000, 900), ("beta", 100, 99)),
                        floor_bp=9000, verdicts=VERDICTS, prefix="probe",
                        binding_by_rate=True)
    assert board.judged_binding == "beta"
    assert board.judged_overall_bp == 9081


def test_plan_board_signed_variance() -> None:
    board = judge_board((("alpha", 10, 8), ("beta", 10, 13),
                         ("gamma", 10, 10)),
                        floor_bp=10000,
                        verdicts=("probe_early", "probe_late", "probe_on"),
                        prefix="probe", against_plan=True)
    assert [line.judged_diff for line in board.judged_lines] == [-2, 3, 0]
    assert [line.judged_verdict for line in board.judged_lines] == [
        "probe_early", "probe_late", "probe_on"]
    assert board.judged_binding == "beta"
    assert board.judged_total_diff == 1


def test_end_to_end_overall_reads_first_to_last() -> None:
    board = judge_board((("alpha", 40, 30), ("beta", 30, 12)),
                        floor_bp=5000, verdicts=VERDICTS, prefix="probe",
                        end_to_end=True)
    assert board.judged_overall_bp == 3000
    assert summary_verdict("probe", 3000, 5000) == "probe_summary_watch"
    assert summary_verdict("probe", 5000, 5000) == "probe_summary_strong"


def test_judge_board_refusals() -> None:
    with refusal_batch("judged_board_refusals") as case:
        case("probe_no_rows", lambda: judge_board(
            (), floor_bp=9000, verdicts=VERDICTS, prefix="probe"))
        case("probe_count_negative", lambda: judge_board(
            (("alpha", -1, 0),), floor_bp=9000, verdicts=VERDICTS,
            prefix="probe"))
        case("probe_floor_range", lambda: judge_board(
            (("alpha", 10, 5),), floor_bp=10001, verdicts=VERDICTS,
            prefix="probe"))
