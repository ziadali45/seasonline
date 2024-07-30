"""Official assessment: observer marks, grading and appointment gates.

Pure functions over caller-supplied marks and dates.  Observer marks
are milli-marks (8400 is 8.400 of 10) so weighted averages stay exact
integers; criteria weights are basis points summing to 10000.  An
official is judged on the trimmed mean of match marks, never on one
observer's outlier, and every gate names its blockers instead of
silently clamping a grade, a date or a conflict away.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _assess_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import add_months, parse_date

MAX_MARK_MILLI = 10_000


class ObserverMark(NamedTuple):
    """One observer's criterion marks for one match, in milli-marks."""

    mark_match_id: int
    mark_observer: str
    mark_criteria: tuple[tuple[str, int], ...]


class MarkAggregate(NamedTuple):
    """Trimmed aggregate of an official's observer marks."""

    aggregate_matches: int
    aggregate_kept: int
    aggregate_trimmed_match_ids: tuple[int, ...]
    aggregate_mean_milli: int
    aggregate_median_milli: int
    aggregate_low_milli: int
    aggregate_high_milli: int
    aggregate_consistency_bp: int
    aggregate_band: str


def _checked_weights(
        weights: Sequence[tuple[str, int]]) -> dict[str, int]:
    """Criterion weights by name; they must total exactly 10000bp."""
    _assess_bad(not weights, "assessment_weights_empty",
                "at least one assessment criterion is required")
    names = [name for name, _weight in weights]
    _assess_bad(any(not name.strip() for name in names),
                "assessment_criterion_blank", "criterion names must be non-blank")
    _assess_bad(len(set(names)) != len(names), "assessment_criterion_duplicate",
                "each criterion is weighted once")
    _assess_bad(any(not 1 <= weight <= 10_000 for _name, weight in weights),
                "assessment_weight_range", "criterion weights lie in 1..10000bp")
    _assess_bad(sum(weight for _name, weight in weights) != 10_000,
                "assessment_weights_total",
                "criterion weights must sum to 10000bp")
    return dict(weights)


def match_mark_milli(mark: ObserverMark,
                     weights: Sequence[tuple[str, int]]) -> int:
    """One match's weighted mark, floored once at the end.

    Every weighted criterion must be marked exactly once; a missing
    or extra criterion refuses rather than renormalising the weights
    around whatever the observer happened to fill in.
    """
    weight_by_name = _checked_weights(weights)
    _assess_bad(mark.mark_match_id < 1, "assessment_match_id",
                "observer mark match id must be positive")
    _assess_bad(not mark.mark_observer.strip(), "assessment_observer_blank",
                "observer name must be non-blank")
    marked = [name for name, _score in mark.mark_criteria]
    _assess_bad(sorted(marked) != sorted(weight_by_name),
                "assessment_criteria_mismatch",
                "marked criteria must match the weighted criteria exactly")
    _assess_bad(any(not 0 <= score <= MAX_MARK_MILLI
                    for _name, score in mark.mark_criteria),
                "assessment_mark_range", "criterion marks lie in 0..10000 milli")
    weighted_total = sum(weight_by_name[name] * score
                         for name, score in mark.mark_criteria)
    return weighted_total // 10_000


def _mark_band(mean_milli: int) -> str:
    """Published band for a mean mark; boundaries belong to the band above."""
    for floor, band in ((9000, "outstanding"), (8500, "strong"),
                        (8000, "sound"), (7500, "developing")):
        if mean_milli >= floor:
            return band
    return "below_standard"


def aggregate_marks(marks: Sequence[ObserverMark],
                    weights: Sequence[tuple[str, int]], *,
                    trim_each_side: int = 1) -> MarkAggregate:
    """Trimmed mean of match marks with the trimmed matches named.

    Trimming drops ``trim_each_side`` highest and lowest match marks,
    but only when at least ``2 * trim + 3`` matches were observed, so
    a small sample is judged whole rather than trimmed to nothing.
    Ties at a trim boundary drop the earliest match id first, keeping
    the result independent of input order.  Consistency is the share
    of kept marks within 500 milli of the kept median.
    """
    _assess_bad(not marks, "assessment_marks_empty",
                "at least one observer mark is required")
    _assess_bad(not 0 <= trim_each_side <= 5, "assessment_trim_range",
                "trim each side must lie in 0..5")
    match_ids = [mark.mark_match_id for mark in marks]
    _assess_bad(len(set(match_ids)) != len(match_ids),
                "assessment_match_duplicate",
                "one observer mark per match in an aggregate")
    scored = sorted((match_mark_milli(mark, weights), mark.mark_match_id)
                    for mark in marks)
    trimming = trim_each_side if len(scored) >= 2 * trim_each_side + 3 else 0
    kept = scored[trimming:len(scored) - trimming] if trimming else scored
    trimmed_ids = tuple(sorted(match_id for _score, match_id
                               in scored[:trimming] + scored[len(scored) - trimming:])) \
        if trimming else ()
    kept_scores = [score for score, _match_id in kept]
    mean_milli = sum(kept_scores) // len(kept_scores)
    middle = len(kept_scores) // 2
    median_milli = (kept_scores[middle] if len(kept_scores) % 2
                    else (kept_scores[middle - 1] + kept_scores[middle]) // 2)
    consistent = sum(1 for score in kept_scores
                     if abs(score - median_milli) <= 500)
    return MarkAggregate(
        aggregate_matches=len(scored), aggregate_kept=len(kept_scores),
        aggregate_trimmed_match_ids=trimmed_ids,
        aggregate_mean_milli=mean_milli, aggregate_median_milli=median_milli,
        aggregate_low_milli=kept_scores[0],
        aggregate_high_milli=kept_scores[-1],
        aggregate_consistency_bp=basis_points_of(consistent, len(kept_scores)),
        aggregate_band=_mark_band(mean_milli))


class GradeVerdict(NamedTuple):
    """Promotion, retention or relegation judgement for one grade."""

    grade_current: int
    grade_recommended: int
    grade_outcome: str
    grade_blockers: tuple[str, ...]
    grade_fitness_valid_until: str
    grade_fitness_days_left: int


def _grade_thresholds(current_grade: int) -> tuple[int, int, int]:
    """(min observed matches, promotion mean, relegation mean) by grade.

    Higher grades demand more observed matches and a higher mean;
    the relegation floor sits 700 milli below the promotion mean so
    one ordinary season neither promotes nor relegates by itself.
    """
    promotion_mean = min(9200, 7800 + 200 * current_grade)
    return 4 + current_grade, promotion_mean, promotion_mean - 700


def grade_verdict(current_grade: int, aggregate: MarkAggregate, *,
                  fitness_passed_on: str, as_of: str,
                  fitness_valid_months: int = 12) -> GradeVerdict:
    """Judge a grade against observed marks and fitness validity.

    Promotion needs the grade's minimum observed matches, the
    promotion mean and a fitness test still valid at ``as_of``
    (valid through the same day ``fitness_valid_months`` later).
    Relegation needs the same evidence base with a mean under the
    relegation floor; too few matches is ``insufficient_evidence``
    and changes nothing, however good or bad the marks look.  The
    top grade cannot promote and the bottom cannot relegate.
    """
    _assess_bad(not 1 <= current_grade <= 10, "assessment_grade_range",
                "official grade must lie in 1..10")
    _assess_bad(not 1 <= fitness_valid_months <= 36,
                "assessment_fitness_validity",
                "fitness validity must lie in 1..36 months")
    fitness_day = parse_date(fitness_passed_on, field="fitness_passed_on")
    judged_day = parse_date(as_of, field="as_of")
    _assess_bad(fitness_day > judged_day, "assessment_fitness_future",
                "fitness test cannot be passed after the reading date")
    valid_until = add_months(fitness_day, fitness_valid_months)
    fitness_days_left = (valid_until - judged_day).days
    min_matches, promotion_mean, relegation_mean = _grade_thresholds(current_grade)
    grade_blockers = tuple(
        blocker for blocker in (
            f"observed_matches:{aggregate.aggregate_matches}/{min_matches}"
            if aggregate.aggregate_matches < min_matches else "",
            f"mean_mark:{aggregate.aggregate_mean_milli}/{promotion_mean}"
            if aggregate.aggregate_mean_milli < promotion_mean else "",
            f"fitness_expired:{-fitness_days_left}d"
            if fitness_days_left < 0 else "") if blocker)
    outcome, recommended = (
        ("insufficient_evidence", current_grade)
        if aggregate.aggregate_matches < min_matches
        else ("relegate", current_grade - 1)
        if aggregate.aggregate_mean_milli < relegation_mean and current_grade > 1
        else ("promote", current_grade + 1)
        if not grade_blockers and current_grade < 10
        else ("retain", current_grade))
    return GradeVerdict(
        grade_current=current_grade, grade_recommended=recommended,
        grade_outcome=outcome, grade_blockers=grade_blockers,
        grade_fitness_valid_until=valid_until.isoformat(),
        grade_fitness_days_left=fitness_days_left)
