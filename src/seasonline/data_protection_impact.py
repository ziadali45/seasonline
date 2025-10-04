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

__all__ = ("ImpactBoard", "ImpactFactor", "ImpactLine", "impact_board")


class ImpactFactor(NamedTuple):
    """One declared DPIA risk factor and its mitigation."""

    impact_factor: str
    impact_likelihood: int
    impact_severity: int
    impact_mitigation_declared: bool
    impact_mitigation_reduction: int


class ImpactLine(NamedTuple):
    """Residual-risk verdict for one factor."""

    impact_line_factor: str
    impact_line_gross_score: int
    impact_line_residual_score: int
    impact_line_verdict: str


class ImpactBoard(NamedTuple):
    """Assessment outcome with consultation gate."""

    impact_lines: tuple[ImpactLine, ...]
    impact_factors: int
    impact_residual_total: int
    impact_high_factors: int
    impact_unmitigated: int
    impact_max_residual: int
    impact_mitigation_coverage_bp: int
    impact_verdict: str


def impact_board(factors: Sequence[ImpactFactor], *,
                 high_score: int = 12,
                 consultation_total: int = 30) -> ImpactBoard:
    """DPIA residual risk per factor with launch gate."""
    refuse_empty(factors, "impact_no_factors",
                 "no impact factors declared")
    refuse_negative("impact_threshold_negative", "impact threshold",
                    high_score, consultation_total)
    lines: list[ImpactLine] = []
    residual_total = high_factors = unmitigated = 0
    for factor in factors:
        _dpia_bad(not 1 <= factor.impact_likelihood <= 5
                  or not 1 <= factor.impact_severity <= 5,
                  "impact_score_out_of_range",
                  f"factor {factor.impact_factor!r} scores must be 1-5")
        refuse_negative("impact_reduction_negative",
                        f"factor {factor.impact_factor!r}",
                        factor.impact_mitigation_reduction)
        gross = factor.impact_likelihood * factor.impact_severity
        reduction = (factor.impact_mitigation_reduction
                     if factor.impact_mitigation_declared else 0)
        residual = max(1, gross - reduction)
        verdict = ("high_residual_risk" if residual >= high_score
                   else "unmitigated" if not factor.impact_mitigation_declared
                   and gross >= high_score
                   else "mitigated" if factor.impact_mitigation_declared
                   else "low_risk")
        high_factors += verdict == "high_residual_risk"
        unmitigated += not factor.impact_mitigation_declared
        residual_total += residual
        lines.append(ImpactLine(factor.impact_factor, gross, residual,
                                verdict))
    lines.sort(key=lambda line: -line.impact_line_residual_score)
    verdict = ("consultation_required"
               if high_factors or residual_total >= consultation_total
               else "proceed_with_mitigations")
    return ImpactBoard(
        tuple(lines), len(lines), residual_total, high_factors,
        unmitigated,
        max(line.impact_line_residual_score for line in lines),
        basis_points_of(len(lines) - unmitigated, len(lines)),
        verdict)
