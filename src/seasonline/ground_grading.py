"""Stadium grading inspection, in basis points and integer cents.

Inspectors score each criterion in basis points (10000 is
flawless) and declare how much of the ground's grade that
criterion carries, again in basis points, so the weights must
sum to exactly 10000 and the weighted score is an exact integer
sum of floored per-criterion contributions.  Bands run A to D,
but a criterion below its declared minimum caps the grade at C
however strong the rest of the ground is: floodlights cannot
compensate for unsafe seating.  The grade also sets how soon
the ground must be re-inspected, and improvement options are
ranked by weighted points gained per cent spent, compared as
exact ratios rather than rounded floats.  Unusable declarations
are refused with stable codes, never corrected or clamped.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "Criterion",
    "CriterionVerdict",
    "GroundGrade",
    "NextGradeGap",
    "grade_band",
    "grade_ground",
    "next_grade_gap",
    "reinspection_days",
    "reinspection_deadline",
)

FULL_BP = 10_000
BAND_FLOORS = (("A", 8_500), ("B", 7_000), ("C", 5_500), ("D", 0))
REINSPECTION_DAYS = {"A": 365, "B": 180, "C": 90, "D": 30}
CAPPED_GRADE = "C"


class Criterion(NamedTuple):
    """One inspected criterion: weight, score and pass minimum."""

    name: str
    weight_bp: int
    score_bp: int
    minimum_bp: int


class CriterionVerdict(NamedTuple):
    """One criterion judged against its minimum."""

    name: str
    weight_bp: int
    score_bp: int
    minimum_bp: int
    contribution_bp: int
    shortfall_bp: int
    passes_minimum: bool


class GroundGrade(NamedTuple):
    """The whole ground graded, with failing criteria named."""

    verdicts: tuple[CriterionVerdict, ...]
    weighted_score_bp: int
    raw_grade: str
    grade: str
    capped: bool
    failing_criteria: tuple[str, ...]
    reinspection_days: int


class NextGradeGap(NamedTuple):
    """Points still needed for the band above, if one exists."""

    next_grade: str | None
    gap_bp: int


def _check(value: int, low: int, high: int, code: str, label: str) -> None:
    if not low <= value <= high:
        raise RefusalError(code, f"{label} {value} outside {low}..{high}")


def grade_band(score_bp: int) -> str:
    """Band for a weighted score: A from 8500, B 7000, C 5500."""
    _check(score_bp, 0, FULL_BP, "ground_score", "score_bp")
    for grade, floor in BAND_FLOORS:
        if score_bp >= floor:
            return grade
    raise RefusalError("ground_score", f"score_bp {score_bp} has no band")


def next_grade_gap(score_bp: int) -> NextGradeGap:
    """Gap to the next band up; zero and ``None`` already at A."""
    grade = grade_band(score_bp)
    floors = dict(BAND_FLOORS)
    order = [name for name, _floor in BAND_FLOORS]
    index = order.index(grade)
    if index == 0:
        return NextGradeGap(next_grade=None, gap_bp=0)
    above = order[index - 1]
    return NextGradeGap(next_grade=above, gap_bp=floors[above] - score_bp)


def reinspection_days(grade: str) -> int:
    """Days until re-inspection: A a year, D a month."""
    if grade not in REINSPECTION_DAYS:
        raise RefusalError("ground_grade", f"unknown grade {grade!r}")
    return REINSPECTION_DAYS[grade]


def reinspection_deadline(grade: str, inspected_on: date) -> date:
    """Calendar deadline for the next inspection of this grade."""
    if type(inspected_on) is not date:
        raise RefusalError("ground_inspection_date", "inspected_on is not a date")
    return inspected_on + timedelta(days=reinspection_days(grade))


def _check_criteria(criteria: tuple[Criterion, ...]) -> None:
    if not criteria:
        raise RefusalError("ground_no_criteria", "no criteria declared")
    for criterion in criteria:
        if not criterion.name.strip():
            raise RefusalError("ground_criterion_name", "criterion name is empty")
        _check(criterion.weight_bp, 1, FULL_BP, "ground_weight", "weight_bp")
        _check(criterion.score_bp, 0, FULL_BP, "ground_score", "score_bp")
        _check(criterion.minimum_bp, 0, FULL_BP,
               "ground_minimum", "minimum_bp")
    if len({criterion.name for criterion in criteria}) != len(criteria):
        raise RefusalError("ground_duplicate_criterion",
                           "criterion names repeat")
    total_weight = sum(criterion.weight_bp for criterion in criteria)
    if total_weight != FULL_BP:
        raise RefusalError(
            "ground_weights_total",
            f"weights sum to {total_weight} bp, not {FULL_BP} bp")


def _verdict(criterion: Criterion) -> CriterionVerdict:
    shortfall = max(0, criterion.minimum_bp - criterion.score_bp)
    return CriterionVerdict(
        name=criterion.name,
        weight_bp=criterion.weight_bp,
        score_bp=criterion.score_bp,
        minimum_bp=criterion.minimum_bp,
        contribution_bp=criterion.weight_bp * criterion.score_bp // FULL_BP,
        shortfall_bp=shortfall,
        passes_minimum=shortfall == 0,
    )


def grade_ground(criteria: tuple[Criterion, ...]) -> GroundGrade:
    """Grade a ground from its inspected criteria.

    The weighted score is the sum of floored contributions, so
    the verdicts always add up to the headline figure exactly.
    Any criterion below its minimum caps an A or B at C; a D
    stays D, and the failing criteria are named in declared
    order so the operator knows what to fix first.
    """
    _check_criteria(criteria)
    verdicts = tuple(_verdict(criterion) for criterion in criteria)
    score = sum(verdict.contribution_bp for verdict in verdicts)
    raw = grade_band(score)
    failing = tuple(verdict.name for verdict in verdicts
                    if not verdict.passes_minimum)
    capped = bool(failing) and raw in ("A", "B")
    grade = CAPPED_GRADE if capped else raw
    return GroundGrade(
        verdicts=verdicts,
        weighted_score_bp=score,
        raw_grade=raw,
        grade=grade,
        capped=capped,
        failing_criteria=failing,
        reinspection_days=reinspection_days(grade),
    )
