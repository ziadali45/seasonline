"""Season sustainability report board."""

from seasonline.errors import InputError
from seasonline.sustainability_report import ReportMetric, report_board
from tests.factories import assert_refusals


def test_report_metrics_judged_by_direction() -> None:
    board = report_board([
        ReportMetric("energy kwh", "kwh", "lower_better", 1000000, 920000),
        ReportMetric("carbon kg", "kg", "lower_better", 900000, 990000),
        ReportMetric("waste diversion bp", "bp", "higher_better",
                     7000, 7600),
        ReportMetric("water litres", "litres", "lower_better",
                     5000000, 5000000),
        ReportMetric("renewable share bp", "bp", "higher_better",
                     6000, 5400),
    ])
    by_metric = {line.report_line_metric: line
                 for line in board.report_lines}
    assert by_metric["energy kwh"].report_line_gap == -80000
    assert by_metric["energy kwh"].report_line_verdict == "target_met"
    assert by_metric["carbon kg"].report_line_gap == 90000
    assert by_metric["carbon kg"].report_line_progress_bp == 9090
    assert by_metric["carbon kg"].report_line_verdict == "target_missed"
    assert by_metric["waste diversion bp"].report_line_progress_bp == 10857
    assert by_metric["water litres"].report_line_verdict == "target_met"
    assert by_metric["renewable share bp"].report_line_gap == 600
    assert board.report_met == 3
    assert board.report_missed == ("carbon kg", "renewable share bp")
    assert board.report_metrics == 5
    assert board.report_met_share_bp == 6000
    assert board.report_closest_miss == "carbon kg"
    assert board.report_missed_lower_better == 1
    assert board.report_missed_higher_better == 1
    assert board.report_verdict == "targets_missed"
    assert board.report_lines[0].report_line_metric == "renewable share bp"


def test_report_all_targets_met() -> None:
    board = report_board([
        ReportMetric("energy kwh", "kwh", "lower_better", 100, 90),
        ReportMetric("diversion bp", "bp", "higher_better", 7000, 7000),
    ])
    assert board.report_met == 2
    assert board.report_missed == ()
    assert board.report_met_share_bp == 10000
    assert board.report_closest_miss is None
    assert board.report_verdict == "all_targets_met"


def test_report_refusals() -> None:
    assert_refusals([
        ("report_no_metrics", lambda: report_board([])),
        ("report_direction_unknown",
         lambda: report_board(
             [ReportMetric("energy", "kwh", "sideways", 1, 1)])),
        ("report_count_negative",
         lambda: report_board(
             [ReportMetric("energy", "kwh", "lower_better", -1, 1)])),
    ], InputError)


def test_report_exact_target_counts_as_met_both_directions() -> None:
    board = report_board([
        ReportMetric("energy", "kwh", "lower_better", 100, 100),
        ReportMetric("diversion", "bp", "higher_better", 7000, 7000),
    ])
    assert board.report_met == 2
    assert all(line.report_line_gap == 0 for line in board.report_lines)


def test_report_zero_actual_lower_better() -> None:
    board = report_board([
        ReportMetric("landfill kg", "kg", "lower_better", 1000, 0)])
    line = board.report_lines[0]
    assert line.report_line_gap == -1000
    assert line.report_line_progress_bp == 0
    assert line.report_line_verdict == "target_met"
    assert board.report_met_share_bp == 10000


def test_report_lines_sorted_by_progress() -> None:
    board = report_board([
        ReportMetric("met", "kwh", "lower_better", 100, 50),
        ReportMetric("missed", "kg", "lower_better", 100, 200),
        ReportMetric("close", "bp", "higher_better", 100, 90),
    ])
    assert [line.report_line_metric for line in board.report_lines] == [
        "missed", "close", "met"]
    assert board.report_closest_miss == "close"


def test_report_missed_by_direction_counts() -> None:
    board = report_board([
        ReportMetric("energy", "kwh", "lower_better", 100, 120),
        ReportMetric("carbon", "kg", "lower_better", 100, 110),
        ReportMetric("diversion", "bp", "higher_better", 7000, 6000),
    ])
    assert board.report_missed_lower_better == 2
    assert board.report_missed_higher_better == 1
    assert board.report_met == 0
    assert board.report_met_share_bp == 0


def test_report_progress_bp_direction_symmetry() -> None:
    lower = report_board([
        ReportMetric("energy", "kwh", "lower_better", 80, 100)])
    higher = report_board([
        ReportMetric("diversion", "bp", "higher_better", 100, 80)])
    assert lower.report_lines[0].report_line_progress_bp == 8000
    assert higher.report_lines[0].report_line_progress_bp == 8000
    assert lower.report_lines[0].report_line_gap == 20
    assert higher.report_lines[0].report_line_gap == 20
    assert lower.report_missed == ("energy",)
    assert higher.report_missed == ("diversion",)
    assert lower.report_closest_miss == "energy"
    assert higher.report_closest_miss == "diversion"
