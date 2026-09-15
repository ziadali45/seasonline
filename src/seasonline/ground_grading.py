"""Stadium grading inspection, in basis points and integer cents.

Weights and scores are basis points summing to exactly 10000,
so the weighted score is an exact sum of floored contributions.
Bands run A to D, but a criterion below its minimum caps the
grade at C: floodlights cannot compensate for unsafe seating.
The grade sets the re-inspection deadline, and improvement
options rank by weighted points per cent, compared as exact
ratios.  Unusable declarations are refused, never corrected.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import cmp_to_key
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "Criterion",
    "CriterionVerdict",
    "GroundGrade",
    "ImprovementOption",
    "ImprovementPlan",
    "NextGradeGap",
    "PlannedStep",
    "grade_band",
    "grade_ground",
    "improvement_plan",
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
        raise RefusalError("ground_duplicate_criterion", "names repeat")
    total_weight = sum(criterion.weight_bp for criterion in criteria)
    if total_weight != FULL_BP:
        raise RefusalError("ground_weights_total",
                           f"weights sum to {total_weight} bp")


def _verdict(criterion: Criterion) -> CriterionVerdict:
    shortfall = max(0, criterion.minimum_bp - criterion.score_bp)
    return CriterionVerdict(
        criterion.name, criterion.weight_bp, criterion.score_bp,
        criterion.minimum_bp,
        criterion.weight_bp * criterion.score_bp // FULL_BP,
        shortfall, shortfall == 0)


def grade_ground(criteria: tuple[Criterion, ...]) -> GroundGrade:
    """Grade a ground; verdicts sum exactly to the headline score.

    A failing minimum caps an A or B at C (a D stays D) and the
    failing criteria are named in declared order.
    """
    _check_criteria(criteria)
    verdicts = tuple(_verdict(criterion) for criterion in criteria)
    score = sum(verdict.contribution_bp for verdict in verdicts)
    raw = grade_band(score)
    failing = tuple(verdict.name for verdict in verdicts
                    if not verdict.passes_minimum)
    capped = bool(failing) and raw in ("A", "B")
    grade = CAPPED_GRADE if capped else raw
    return GroundGrade(verdicts, score, raw, grade, capped, failing,
                       reinspection_days(grade))


class ImprovementOption(NamedTuple):
    """One possible fix: cost and the score gain it buys."""

    criterion: str
    cost_cents: int
    gain_bp: int


class PlannedStep(NamedTuple):
    """One option ranked, with its selection under the budget."""

    criterion: str
    cost_cents: int
    effective_gain_bp: int
    weighted_gain_bp: int
    milli_bp_per_cent: int
    selected: bool
    cumulative_cost_cents: int


class ImprovementPlan(NamedTuple):
    """Ranked options, the funded subset and the projected grade."""

    steps: tuple[PlannedStep, ...]
    selected_criteria: tuple[str, ...]
    total_cost_cents: int
    remaining_budget_cents: int
    current_score_bp: int
    projected_score_bp: int
    projected_grade: str
    still_failing_criteria: tuple[str, ...]


def _more_efficient(first: PlannedStep, second: PlannedStep) -> int:
    """Exact points-per-cent order, cheaper then name on ties."""
    left = first.weighted_gain_bp * second.cost_cents
    right = second.weighted_gain_bp * first.cost_cents
    if left != right:
        return -1 if left > right else 1
    if first.cost_cents != second.cost_cents:
        return -1 if first.cost_cents < second.cost_cents else 1
    return (first.criterion > second.criterion) - (
        first.criterion < second.criterion)


def improvement_plan(criteria: tuple[Criterion, ...],
                     options: tuple[ImprovementOption, ...], *,
                     budget_cents: int) -> ImprovementPlan:
    """Rank fixes by weighted points per cent and fund greedily.

    Gains cap at the headroom to flawless.  An unaffordable step
    is skipped, not fatal, as a cheaper fix below may still fit;
    the projected grade re-grades in full, minimum cap included.
    """
    current = grade_ground(criteria)
    _check(budget_cents, 0, 100_000_000, "ground_budget", "budget_cents")
    if not options:
        raise RefusalError("ground_no_improvements", "no options declared")
    by_name = {criterion.name: criterion for criterion in criteria}
    if len({option.criterion for option in options}) != len(options):
        raise RefusalError("ground_duplicate_improvement", "options repeat")
    ranked: list[PlannedStep] = []
    for option in options:
        if option.criterion not in by_name:
            raise RefusalError("ground_unknown_criterion",
                               f"unknown criterion {option.criterion!r}")
        _check(option.cost_cents, 1, 100_000_000,
               "ground_improvement_cost", "cost_cents")
        _check(option.gain_bp, 1, FULL_BP,
               "ground_improvement_gain", "gain_bp")
        criterion = by_name[option.criterion]
        effective = min(option.gain_bp, FULL_BP - criterion.score_bp)
        if effective == 0:
            raise RefusalError("ground_no_gain",
                               f"{option.criterion} is already flawless")
        weighted = criterion.weight_bp * effective // FULL_BP
        ranked.append(PlannedStep(
            criterion=option.criterion, cost_cents=option.cost_cents,
            effective_gain_bp=effective, weighted_gain_bp=weighted,
            milli_bp_per_cent=weighted * 1_000 // option.cost_cents,
            selected=False, cumulative_cost_cents=0))
    ranked.sort(key=cmp_to_key(_more_efficient))
    steps: list[PlannedStep] = []
    spent = 0
    gains: dict[str, int] = {}
    for step in ranked:
        selected = step.cost_cents <= budget_cents - spent
        if selected:
            spent += step.cost_cents
            gains[step.criterion] = step.effective_gain_bp
        steps.append(step._replace(selected=selected,
                                   cumulative_cost_cents=spent))
    projected = grade_ground(tuple(
        criterion._replace(
            score_bp=criterion.score_bp + gains.get(criterion.name, 0))
        for criterion in criteria))
    return ImprovementPlan(
        tuple(steps),
        tuple(step.criterion for step in steps if step.selected),
        spent, budget_cents - spent, current.weighted_score_bp,
        projected.weighted_score_bp, projected.grade,
        projected.failing_criteria)
