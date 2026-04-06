"""Data protection impact assessment for new processing.

New processing (video analysis, biometric entry, location
tracking) is assessed before it starts: declared risk
factors score likelihood and severity, mitigations reduce
the residual score only when declared in place, and high
residual risk requires consultation before launch, named
per factor rather than hidden in a total.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _dpia_bad
from seasonline.money import basis_points_of

__all__ = ("PrivacyimpactBoard", "PrivacyimpactFactor", "PrivacyimpactLine", "privacyimpact_board")


class PrivacyimpactFactor(NamedTuple):
    """One declared DPIA risk factor and its mitigation."""

    privacyimpact_factor: str
    privacyimpact_likelihood: int
    privacyimpact_severity: int
    privacyimpact_mitigation_declared: bool
    privacyimpact_mitigation_reduction: int


class PrivacyimpactLine(NamedTuple):
    """Residual-risk verdict for one factor."""

    privacyimpact_line_factor: str
    privacyimpact_line_gross_score: int
    privacyimpact_line_residual_score: int
    privacyimpact_line_verdict: str


class PrivacyimpactBoard(NamedTuple):
    """Assessment outcome with consultation gate."""

    privacyimpact_lines: tuple[PrivacyimpactLine, ...]
    privacyimpact_factors: int
    privacyimpact_residual_total: int
    privacyimpact_high_factors: int
    privacyimpact_unmitigated: int
    privacyimpact_max_residual: int
    privacyimpact_mitigation_coverage_bp: int
    privacyimpact_verdict: str


def privacyimpact_board(factors: Sequence[PrivacyimpactFactor], *,
                 high_score: int = 12,
                 consultation_total: int = 30) -> PrivacyimpactBoard:
    """DPIA residual risk per factor with launch gate."""
    refuse_empty(factors, "privacyimpact_no_factors",
                 "no impact factors declared")
    refuse_negative("privacyimpact_threshold_negative", "impact threshold",
                    high_score, consultation_total)
    lines: list[PrivacyimpactLine] = []
    residual_total = high_factors = unmitigated = 0
    for factor in factors:
        _dpia_bad(not 1 <= factor.privacyimpact_likelihood <= 5
                  or not 1 <= factor.privacyimpact_severity <= 5,
                  "privacyimpact_score_out_of_range",
                  f"factor {factor.privacyimpact_factor!r} scores must be 1-5")
        refuse_negative("privacyimpact_reduction_negative",
                        f"factor {factor.privacyimpact_factor!r}",
                        factor.privacyimpact_mitigation_reduction)
        gross = factor.privacyimpact_likelihood * factor.privacyimpact_severity
        reduction = (factor.privacyimpact_mitigation_reduction
                     if factor.privacyimpact_mitigation_declared else 0)
        residual = max(1, gross - reduction)
        verdict = ("high_residual_risk" if residual >= high_score
                   else "unmitigated" if not factor.privacyimpact_mitigation_declared
                   and gross >= high_score
                   else "mitigated" if factor.privacyimpact_mitigation_declared
                   else "low_risk")
        high_factors += verdict == "high_residual_risk"
        unmitigated += not factor.privacyimpact_mitigation_declared
        residual_total += residual
        lines.append(PrivacyimpactLine(factor.privacyimpact_factor, gross, residual,
                                verdict))
    lines.sort(key=lambda line: -line.privacyimpact_line_residual_score)
    verdict = ("consultation_required"
               if high_factors or residual_total >= consultation_total
               else "proceed_with_mitigations")
    return PrivacyimpactBoard(
        tuple(lines), len(lines), residual_total, high_factors,
        unmitigated,
        max(line.privacyimpact_line_residual_score for line in lines),
        basis_points_of(len(lines) - unmitigated, len(lines)),
        verdict)
