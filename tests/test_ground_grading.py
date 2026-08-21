"""Ground grading: bands, minimum cap, deadlines, improvement plan."""

from collections.abc import Callable
from datetime import date, datetime

import pytest

from seasonline.errors import RefusalError
from seasonline.ground_grading import (
    Criterion,
    grade_band,
    grade_ground,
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


def test_grade_bands_at_boundaries() -> None:
    assert [grade_band(score) for score in
            (10_000, 8_500, 8_499, 7_000, 6_999, 5_500, 5_499, 0)] == [
                "A", "A", "B", "B", "C", "C", "D", "D"]
    assert next_grade_gap(8_225).next_grade == "A"
    assert next_grade_gap(8_225).gap_bp == 275
    assert next_grade_gap(5_499).next_grade == "C"
    assert next_grade_gap(5_499).gap_bp == 1
    assert next_grade_gap(8_500).next_grade is None
    assert next_grade_gap(8_500).gap_bp == 0


def test_failing_minimum_caps_grade_at_c() -> None:
    result = grade_ground(GROUND)
    assert [v.contribution_bp for v in result.verdicts] == [
        3_600, 2_000, 1_200, 1_425]
    assert result.weighted_score_bp == 8_225
    assert result.raw_grade == "B"
    assert result.grade == "C"
    assert result.capped is True
    assert result.failing_criteria == ("seating",)
    assert result.reinspection_days == 90
    seating = result.verdicts[2]
    assert seating.shortfall_bp == 500
    assert seating.passes_minimum is False
    assert result.verdicts[0].passes_minimum is True


def test_clean_ground_keeps_its_band() -> None:
    result = grade_ground((Criterion("pitch", 10_000, 8_500, 8_500),))
    assert (result.grade, result.capped, result.failing_criteria) == (
        "A", False, ())
    assert result.reinspection_days == 365
    poor = grade_ground((Criterion("pitch", 10_000, 4_000, 6_000),))
    assert (poor.raw_grade, poor.grade, poor.capped) == ("D", "D", False)
    assert poor.failing_criteria == ("pitch",)
    assert poor.reinspection_days == 30


def test_reinspection_deadline_from_grade() -> None:
    assert [reinspection_days(grade) for grade in "ABCD"] == [
        365, 180, 90, 30]
    assert reinspection_deadline("D", date(2026, 12, 27)) == date(2027, 1, 26)
    assert reinspection_deadline("A", date(2026, 1, 1)) == date(2027, 1, 1)
    assert reinspection_deadline("C", date(2026, 12, 27)) == date(2027, 3, 27)


@pytest.mark.parametrize(("call", "code"), [
    (lambda: grade_ground(()), "ground_no_criteria"),
    (lambda: grade_ground((Criterion(" ", 10_000, 5_000, 0),)),
     "ground_criterion_name"),
    (lambda: grade_ground((Criterion("pitch", 0, 5_000, 0),)),
     "ground_weight"),
    (lambda: grade_ground((Criterion("pitch", 10_000, 10_001, 0),)),
     "ground_score"),
    (lambda: grade_ground((Criterion("pitch", 10_000, 5_000, -1),)),
     "ground_minimum"),
    (lambda: grade_ground((Criterion("pitch", 5_000, 5_000, 0),
                           Criterion("pitch", 5_000, 5_000, 0))),
     "ground_duplicate_criterion"),
    (lambda: grade_ground((Criterion("pitch", 9_999, 5_000, 0),)),
     "ground_weights_total"),
    (lambda: grade_band(-1), "ground_score"),
    (lambda: reinspection_days("E"), "ground_grade"),
    (lambda: reinspection_deadline("A", datetime(2026, 1, 1)),
     "ground_inspection_date"),
])
def test_grading_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
