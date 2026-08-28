"""Ground grading: bands, minimum cap, deadlines, improvement plan."""

from collections.abc import Callable
from datetime import date, datetime

import pytest

from seasonline.errors import RefusalError
from seasonline.ground_grading import (
    Criterion,
    ImprovementOption,
    grade_band,
    grade_ground,
    improvement_plan,
    next_grade_gap,
    reinspection_days,
    reinspection_deadline,
)

GROUND = (
    Criterion("pitch", 4_000, 9_000, 7_000),
    Criterion("floodlights", 2_500, 8_000, 7_500),
    Criterion("seating", 2_000, 6_000, 6_500),
    Criterion("safety", 1_500, 9_500, 9_000),
)
OPTIONS = (
    ImprovementOption("pitch", 20_000, 500),
    ImprovementOption("seating", 10_000, 2_000),
    ImprovementOption("floodlights", 5_000, 1_000),
    ImprovementOption("safety", 1_000, 1_000),
)


def test_grade_bands_at_boundaries() -> None:
    scores = (10_000, 8_500, 8_499, 7_000, 6_999, 5_500, 5_499, 0)
    assert [grade_band(score) for score in scores] == list("AABBCCDD")
    assert next_grade_gap(8_225) == ("A", 275)
    assert next_grade_gap(5_499) == ("C", 1)
    assert next_grade_gap(8_500) == (None, 0)


def test_failing_minimum_caps_grade_at_c() -> None:
    result = grade_ground(GROUND)
    assert [v.contribution_bp for v in result.verdicts] == [
        3_600, 2_000, 1_200, 1_425]
    assert (result.weighted_score_bp, result.raw_grade, result.grade,
            result.capped, result.failing_criteria,
            result.reinspection_days) == (8_225, "B", "C", True,
                                          ("seating",), 90)
    seating = result.verdicts[2]
    assert (seating.shortfall_bp, seating.passes_minimum) == (500, False)
    assert result.verdicts[0].passes_minimum is True


def test_clean_and_poor_grounds_keep_their_band() -> None:
    clean = grade_ground((Criterion("pitch", 10_000, 8_500, 8_500),))
    assert (clean.grade, clean.capped, clean.failing_criteria,
            clean.reinspection_days) == ("A", False, (), 365)
    poor = grade_ground((Criterion("pitch", 10_000, 4_000, 6_000),))
    assert (poor.raw_grade, poor.grade, poor.capped,
            poor.failing_criteria, poor.reinspection_days) == (
                "D", "D", False, ("pitch",), 30)


def test_reinspection_deadline_from_grade() -> None:
    assert [reinspection_days(grade) for grade in "ABCD"] == [365, 180, 90, 30]
    assert reinspection_deadline("D", date(2026, 12, 27)) == date(2027, 1, 26)
    assert reinspection_deadline("A", date(2026, 1, 1)) == date(2027, 1, 1)
    assert reinspection_deadline("C", date(2026, 12, 27)) == date(2027, 3, 27)


def _one(name: str, weight: int, score: int, minimum: int) -> object:
    return grade_ground((Criterion(name, weight, score, minimum),))


@pytest.mark.parametrize(("call", "code"), [
    (lambda: grade_ground(()), "ground_no_criteria"),
    (lambda: _one(" ", 10_000, 5_000, 0), "ground_criterion_name"),
    (lambda: _one("pitch", 0, 5_000, 0), "ground_weight"),
    (lambda: _one("pitch", 10_000, 10_001, 0), "ground_score"),
    (lambda: _one("pitch", 10_000, 5_000, -1), "ground_minimum"),
    (lambda: grade_ground((Criterion("pitch", 5_000, 5_000, 0),
                           Criterion("pitch", 5_000, 5_000, 0))),
     "ground_duplicate_criterion"),
    (lambda: _one("pitch", 9_999, 5_000, 0), "ground_weights_total"),
    (lambda: grade_band(-1), "ground_score"),
    (lambda: reinspection_days("E"), "ground_grade"),
    (lambda: reinspection_deadline("A", datetime(2026, 1, 1)),
     "ground_inspection_date"),
])
def test_grading_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code


def test_improvement_plan_ranks_by_points_per_cent() -> None:
    plan = improvement_plan(GROUND, OPTIONS, budget_cents=16_000)
    assert [step.criterion for step in plan.steps] == [
        "safety", "floodlights", "seating", "pitch"]
    assert [step.weighted_gain_bp for step in plan.steps] == [75, 250, 400, 200]
    assert [step.milli_bp_per_cent for step in plan.steps] == [75, 50, 40, 10]
    # Safety can only gain the 500 bp headroom to flawless.
    assert plan.steps[0].effective_gain_bp == 500
    assert plan.selected_criteria == ("safety", "floodlights", "seating")
    assert [step.cumulative_cost_cents for step in plan.steps] == [
        1_000, 6_000, 16_000, 16_000]
    assert (plan.total_cost_cents, plan.remaining_budget_cents,
            plan.current_score_bp, plan.projected_score_bp,
            plan.projected_grade, plan.still_failing_criteria) == (
                16_000, 0, 8_225, 8_950, "A", ())


def test_improvement_plan_skips_unaffordable_and_keeps_cap() -> None:
    plan = improvement_plan(GROUND, OPTIONS, budget_cents=6_000)
    assert plan.selected_criteria == ("safety", "floodlights")
    # Projected 8550 is raw A, but seating still fails, so capped at C.
    assert (plan.projected_score_bp, plan.projected_grade,
            plan.still_failing_criteria) == (8_550, "C", ("seating",))
    empty = improvement_plan(GROUND, OPTIONS, budget_cents=0)
    assert empty.selected_criteria == ()
    assert empty.projected_score_bp == empty.current_score_bp == 8_225


def test_improvement_ties_break_cheaper_then_name() -> None:
    criteria = (Criterion("beta", 5_000, 0, 0), Criterion("alpha", 5_000, 0, 0))
    options = (ImprovementOption("beta", 2_000, 1_000),
               ImprovementOption("alpha", 1_000, 500))
    plan = improvement_plan(criteria, options, budget_cents=3_000)
    assert [step.criterion for step in plan.steps] == ["alpha", "beta"]
    assert [step.milli_bp_per_cent for step in plan.steps] == [250, 250]


def _option(name: str, cost: int, gain: int) -> object:
    return improvement_plan(GROUND, (ImprovementOption(name, cost, gain),),
                            budget_cents=100)


@pytest.mark.parametrize(("call", "code"), [
    (lambda: improvement_plan(GROUND, (), budget_cents=1),
     "ground_no_improvements"),
    (lambda: improvement_plan(GROUND, OPTIONS, budget_cents=-1), "ground_budget"),
    (lambda: _option("roof", 100, 100), "ground_unknown_criterion"),
    (lambda: _option("pitch", 0, 100), "ground_improvement_cost"),
    (lambda: _option("pitch", 100, 0), "ground_improvement_gain"),
    (lambda: improvement_plan(GROUND, OPTIONS + OPTIONS[:1], budget_cents=100),
     "ground_duplicate_improvement"),
    (lambda: improvement_plan((Criterion("pitch", 10_000, 10_000, 0),),
                              (ImprovementOption("pitch", 100, 100),),
                              budget_cents=100), "ground_no_gain"),
])
def test_improvement_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
