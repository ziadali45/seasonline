"""Data protection impact assessment board."""

from seasonline.data_protection_impact import PrivacyimpactFactor, privacyimpact_board
from tests.factories import refusal_batch


def test_impact_residual_risk_and_gate() -> None:
    board = privacyimpact_board((
        PrivacyimpactFactor("biometric entry", 3, 5, True, 6),
        PrivacyimpactFactor("location tracking", 4, 4, False, 0),
        PrivacyimpactFactor("video analysis", 2, 3, True, 2),
        PrivacyimpactFactor("marketing profiling", 2, 2, False, 0),
    ))
    by_factor = {line.privacyimpact_line_factor: line
                 for line in board.privacyimpact_lines}
    biometric = by_factor["biometric entry"]
    assert biometric.privacyimpact_line_gross_score == 15
    assert biometric.privacyimpact_line_residual_score == 9
    assert biometric.privacyimpact_line_verdict == "mitigated"
    location = by_factor["location tracking"]
    assert location.privacyimpact_line_residual_score == 16
    assert location.privacyimpact_line_verdict == "high_residual_risk"
    assert by_factor["video analysis"].privacyimpact_line_residual_score == 4
    assert by_factor["marketing profiling"].privacyimpact_line_verdict == "low_risk"
    assert board.privacyimpact_residual_total == 33
    assert board.privacyimpact_high_factors == 1
    assert board.privacyimpact_factors == 4
    assert board.privacyimpact_unmitigated == 2
    assert board.privacyimpact_max_residual == 16
    assert board.privacyimpact_mitigation_coverage_bp == 5000
    assert board.privacyimpact_verdict == "consultation_required"
    assert board.privacyimpact_lines[0].privacyimpact_line_factor == "location tracking"


def test_impact_proceed_when_mitigated() -> None:
    board = privacyimpact_board((
        PrivacyimpactFactor("video analysis", 3, 4, True, 8),
        PrivacyimpactFactor("ticketing analytics", 2, 2, True, 1),
    ))
    assert board.privacyimpact_residual_total == 7
    assert board.privacyimpact_high_factors == 0
    assert board.privacyimpact_verdict == "proceed_with_mitigations"


def test_impact_undeclared_mitigation_ignored() -> None:
    board = privacyimpact_board([
        PrivacyimpactFactor("biometric entry", 2, 5, False, 9)])
    line = board.privacyimpact_lines[0]
    assert line.privacyimpact_line_residual_score == 10
    assert line.privacyimpact_line_verdict == "low_risk"


def test_impact_refusals() -> None:
    with refusal_batch("privacyimpact_refusals") as case:
        case("privacyimpact_no_factors", lambda: privacyimpact_board([]))
        case("privacyimpact_score_out_of_range",
         lambda: privacyimpact_board([PrivacyimpactFactor("x", 6, 1, False, 0)]))
        case("privacyimpact_score_out_of_range",
         lambda: privacyimpact_board([PrivacyimpactFactor("x", 1, 0, False, 0)]))
        case("privacyimpact_reduction_negative",
         lambda: privacyimpact_board([PrivacyimpactFactor("x", 1, 1, True, -1)]))


def test_impact_consultation_on_total_alone() -> None:
    board = privacyimpact_board((
        PrivacyimpactFactor("factor a", 3, 3, True, 0),
        PrivacyimpactFactor("factor b", 3, 3, True, 0),
        PrivacyimpactFactor("factor c", 3, 3, True, 0),
        PrivacyimpactFactor("factor d", 3, 1, True, 0),
    ))
    assert board.privacyimpact_high_factors == 0
    assert board.privacyimpact_residual_total == 30
    assert board.privacyimpact_verdict == "consultation_required"


def test_impact_residual_floor_is_one() -> None:
    board = privacyimpact_board([PrivacyimpactFactor("minor", 1, 2, True, 99)])
    assert board.privacyimpact_lines[0].privacyimpact_line_residual_score == 1
    assert board.privacyimpact_max_residual == 1
    assert board.privacyimpact_unmitigated == 0


def test_impact_thresholds_declared() -> None:
    factors = [PrivacyimpactFactor("tracking", 4, 4, True, 4)]
    board = privacyimpact_board(factors, high_score=16, consultation_total=99)
    assert board.privacyimpact_lines[0].privacyimpact_line_residual_score == 12
    assert board.privacyimpact_high_factors == 0
    assert board.privacyimpact_verdict == "proceed_with_mitigations"
    strict = privacyimpact_board(factors, high_score=12, consultation_total=99)
    assert strict.privacyimpact_high_factors == 1
    assert strict.privacyimpact_verdict == "consultation_required"


def test_impact_lines_sorted_by_residual() -> None:
    board = privacyimpact_board((
        PrivacyimpactFactor("low", 1, 1, False, 0),
        PrivacyimpactFactor("high", 5, 5, True, 5),
        PrivacyimpactFactor("mid", 3, 3, False, 0),
    ))
    assert [line.privacyimpact_line_factor for line in board.privacyimpact_lines] == [
        "high", "mid", "low"]
    assert board.privacyimpact_max_residual == 20


def test_impact_mitigation_coverage_full() -> None:
    board = privacyimpact_board((
        PrivacyimpactFactor("a", 2, 2, True, 1),
        PrivacyimpactFactor("b", 2, 3, True, 2),
    ))
    assert board.privacyimpact_mitigation_coverage_bp == 10000
    assert board.privacyimpact_unmitigated == 0
