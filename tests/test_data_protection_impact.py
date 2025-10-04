"""Data protection impact assessment board."""

from seasonline.data_protection_impact import ImpactFactor, impact_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_impact_residual_risk_and_gate() -> None:
    board = impact_board([
        ImpactFactor("biometric entry", 3, 5, True, 6),
        ImpactFactor("location tracking", 4, 4, False, 0),
        ImpactFactor("video analysis", 2, 3, True, 2),
        ImpactFactor("marketing profiling", 2, 2, False, 0),
    ])
    by_factor = {line.impact_line_factor: line
                 for line in board.impact_lines}
    biometric = by_factor["biometric entry"]
    assert biometric.impact_line_gross_score == 15
    assert biometric.impact_line_residual_score == 9
    assert biometric.impact_line_verdict == "mitigated"
    location = by_factor["location tracking"]
    assert location.impact_line_residual_score == 16
    assert location.impact_line_verdict == "high_residual_risk"
    assert by_factor["video analysis"].impact_line_residual_score == 4
    assert by_factor["marketing profiling"].impact_line_verdict == "low_risk"
    assert board.impact_residual_total == 33
    assert board.impact_high_factors == 1
    assert board.impact_factors == 4
    assert board.impact_unmitigated == 2
    assert board.impact_max_residual == 16
    assert board.impact_mitigation_coverage_bp == 5000
    assert board.impact_verdict == "consultation_required"
    assert board.impact_lines[0].impact_line_factor == "location tracking"


def test_impact_proceed_when_mitigated() -> None:
    board = impact_board([
        ImpactFactor("video analysis", 3, 4, True, 8),
        ImpactFactor("ticketing analytics", 2, 2, True, 1),
    ])
    assert board.impact_residual_total == 7
    assert board.impact_high_factors == 0
    assert board.impact_verdict == "proceed_with_mitigations"


def test_impact_undeclared_mitigation_ignored() -> None:
    board = impact_board([
        ImpactFactor("biometric entry", 2, 5, False, 9)])
    line = board.impact_lines[0]
    assert line.impact_line_residual_score == 10
    assert line.impact_line_verdict == "low_risk"


def test_impact_refusals() -> None:
    assert_refusals([
        ("impact_no_factors", lambda: impact_board([])),
        ("impact_score_out_of_range",
         lambda: impact_board([ImpactFactor("x", 6, 1, False, 0)])),
        ("impact_score_out_of_range",
         lambda: impact_board([ImpactFactor("x", 1, 0, False, 0)])),
        ("impact_reduction_negative",
         lambda: impact_board([ImpactFactor("x", 1, 1, True, -1)])),
    ], InputError)


def test_impact_consultation_on_total_alone() -> None:
    board = impact_board([
        ImpactFactor("factor a", 3, 3, True, 0),
        ImpactFactor("factor b", 3, 3, True, 0),
        ImpactFactor("factor c", 3, 3, True, 0),
        ImpactFactor("factor d", 3, 1, True, 0),
    ])
    assert board.impact_high_factors == 0
    assert board.impact_residual_total == 30
    assert board.impact_verdict == "consultation_required"


def test_impact_residual_floor_is_one() -> None:
    board = impact_board([ImpactFactor("minor", 1, 2, True, 99)])
    assert board.impact_lines[0].impact_line_residual_score == 1
    assert board.impact_max_residual == 1
    assert board.impact_unmitigated == 0


def test_impact_thresholds_declared() -> None:
    factors = [ImpactFactor("tracking", 4, 4, True, 4)]
    board = impact_board(factors, high_score=16, consultation_total=99)
    assert board.impact_lines[0].impact_line_residual_score == 12
    assert board.impact_high_factors == 0
    assert board.impact_verdict == "proceed_with_mitigations"
    strict = impact_board(factors, high_score=12, consultation_total=99)
    assert strict.impact_high_factors == 1
    assert strict.impact_verdict == "consultation_required"


def test_impact_lines_sorted_by_residual() -> None:
    board = impact_board([
        ImpactFactor("low", 1, 1, False, 0),
        ImpactFactor("high", 5, 5, True, 5),
        ImpactFactor("mid", 3, 3, False, 0),
    ])
    assert [line.impact_line_factor for line in board.impact_lines] == [
        "high", "mid", "low"]
    assert board.impact_max_residual == 20


def test_impact_mitigation_coverage_full() -> None:
    board = impact_board([
        ImpactFactor("a", 2, 2, True, 1),
        ImpactFactor("b", 2, 3, True, 2),
    ])
    assert board.impact_mitigation_coverage_bp == 10000
    assert board.impact_unmitigated == 0
