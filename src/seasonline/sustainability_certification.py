"""Venue sustainability certification against declared criteria.

Certification criteria are declared with weights and whether
each is mandatory; a venue certifies only when every mandatory
criterion passes and the weighted score clears the declared
threshold, so a high score built on easy criteria cannot
mask a failed mandatory one.  Failed criteria are named.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("CertificationBoard", "CertificationCriterion",
           "CertificationLine", "certification_board")


class CertificationCriterion(NamedTuple):
    """One declared certification criterion for a venue."""

    certify_criterion: str
    certify_weight: int
    certify_mandatory: bool
    certify_passed: bool


class CertificationLine(NamedTuple):
    """Verdict for one certification criterion."""

    certify_line_criterion: str
    certify_line_weight: int
    certify_line_verdict: str


class CertificationBoard(NamedTuple):
    """Certification outcome with failed criteria named."""

    certify_lines: tuple[CertificationLine, ...]
    certify_score_bp: int
    certify_mandatory_failed: tuple[str, ...]
    certify_verdict: str


def certification_board(criteria: Sequence[CertificationCriterion], *,
                        threshold_bp: int = 7000) -> CertificationBoard:
    """Weighted certification score with mandatory gates."""
    refuse_empty(criteria, "certification_no_criteria",
                 "no certification criteria declared")
    lines: list[CertificationLine] = []
    mandatory_failed: list[str] = []
    weight_total = weight_passed = 0
    for criterion in criteria:
        refuse_negative("certification_weight_negative",
                        f"criterion {criterion.certify_criterion!r}",
                        criterion.certify_weight)
        verdict = ("passed" if criterion.certify_passed
                   else "mandatory_failed" if criterion.certify_mandatory
                   else "failed")
        if verdict == "mandatory_failed":
            mandatory_failed.append(criterion.certify_criterion)
        weight_total += criterion.certify_weight
        weight_passed += (criterion.certify_weight
                          if criterion.certify_passed else 0)
        lines.append(CertificationLine(criterion.certify_criterion,
                                       criterion.certify_weight,
                                       verdict))
    score_bp = basis_points_of(weight_passed, weight_total)
    verdict = ("mandatory_criteria_failed" if mandatory_failed
               else "certified" if score_bp >= threshold_bp
               else "below_threshold")
    lines.sort(key=lambda line: -line.certify_line_weight)
    return CertificationBoard(tuple(lines), score_bp,
                              tuple(sorted(mandatory_failed)), verdict)
