"""Observer mark aggregation: weighted criteria and outlier trimming."""

import random

from seasonline.errors import InputError
from seasonline.official_assessment import (
    ObserverMark,
    aggregate_marks,
    match_mark_milli,
)
from tests.factories import assert_refusals

WEIGHTS = (("control", 5000), ("fitness", 2000), ("communication", 3000))


def _mark(match_id: int, control: int, fitness: int,
          communication: int) -> ObserverMark:
    return ObserverMark(match_id, f"Observer {match_id}",
                        (("control", control), ("fitness", fitness),
                         ("communication", communication)))


def _flat(match_id: int, score: int) -> ObserverMark:
    return _mark(match_id, score, score, score)


def test_weighted_match_mark_floors_once() -> None:
    # (5000*8401 + 2000*8000 + 3000*9000) // 10000 = 8500 (8500.5 floored)
    assert match_mark_milli(_mark(1, 8401, 8000, 9000), WEIGHTS) == 8500
    assert match_mark_milli(_flat(2, 10000), WEIGHTS) == 10000
    assert match_mark_milli(_flat(3, 0), WEIGHTS) == 0


def test_aggregate_trims_outliers_and_names_them() -> None:
    marks = [_flat(11, 6000), _flat(12, 8200), _flat(13, 8400),
             _flat(14, 8600), _flat(15, 9800)]
    judged = aggregate_marks(marks, WEIGHTS)
    assert (judged.aggregate_matches, judged.aggregate_kept) == (5, 3)
    assert judged.aggregate_trimmed_match_ids == (11, 15)
    assert judged.aggregate_mean_milli == 8400
    assert judged.aggregate_median_milli == 8400
    assert (judged.aggregate_low_milli, judged.aggregate_high_milli) == (8200, 8600)
    assert judged.aggregate_consistency_bp == 10000
    assert judged.aggregate_band == "sound"


def test_aggregate_small_sample_is_judged_whole() -> None:
    judged = aggregate_marks([_flat(1, 7000), _flat(2, 9000)], WEIGHTS)
    assert judged.aggregate_kept == 2
    assert judged.aggregate_trimmed_match_ids == ()
    assert (judged.aggregate_mean_milli, judged.aggregate_median_milli) == (8000, 8000)
    assert judged.aggregate_consistency_bp == 0
    untrimmed = aggregate_marks([_flat(n, 8000 + n) for n in range(1, 8)],
                                WEIGHTS, trim_each_side=0)
    assert untrimmed.aggregate_kept == 7


def test_aggregate_bands_at_boundaries() -> None:
    for score, band in ((9000, "outstanding"), (8999, "strong"),
                        (8500, "strong"), (8000, "sound"),
                        (7500, "developing"), (7499, "below_standard")):
        assert aggregate_marks([_flat(1, score)], WEIGHTS).aggregate_band == band


def test_assessment_refusals() -> None:
    good = _flat(1, 8000)
    assessment_cases = (
        ("assessment_weights_empty", lambda: match_mark_milli(good, ())),
        ("assessment_criterion_blank",
         lambda: match_mark_milli(good, ((" ", 10000),))),
        ("assessment_criterion_duplicate",
         lambda: match_mark_milli(good, (("control", 5000), ("control", 5000)))),
        ("assessment_weight_range",
         lambda: match_mark_milli(good, (("control", 0), ("fitness", 10000)))),
        ("assessment_weights_total",
         lambda: match_mark_milli(good, (("control", 9999),))),
        ("assessment_match_id", lambda: match_mark_milli(_flat(0, 8000), WEIGHTS)),
        ("assessment_observer_blank",
         lambda: match_mark_milli(good._replace(mark_observer=" "), WEIGHTS)),
        ("assessment_criteria_mismatch",
         lambda: match_mark_milli(good._replace(
             mark_criteria=(("control", 8000),)), WEIGHTS)),
        ("assessment_mark_range",
         lambda: match_mark_milli(_flat(1, 10001), WEIGHTS)),
        ("assessment_marks_empty", lambda: aggregate_marks([], WEIGHTS)),
        ("assessment_trim_range",
         lambda: aggregate_marks([good], WEIGHTS, trim_each_side=6)),
        ("assessment_match_duplicate",
         lambda: aggregate_marks([good, good], WEIGHTS)),
    )
    assert_refusals(assessment_cases, InputError)


def test_aggregate_property_order_independent_and_bounded() -> None:
    rng = random.Random(260501)
    for assessment_trial in range(80):
        marks = [_flat(mark_index + 1, rng.randint(5000, 10000))
                 for mark_index in range(rng.randint(1, 14))]
        property_judged = aggregate_marks(marks, WEIGHTS)
        shuffled = marks[:]
        rng.shuffle(shuffled)
        assert aggregate_marks(shuffled, WEIGHTS) == property_judged
        assert property_judged.aggregate_low_milli <= property_judged.aggregate_mean_milli \
            <= property_judged.aggregate_high_milli
        assert property_judged.aggregate_kept + len(property_judged.aggregate_trimmed_match_ids) \
            == property_judged.aggregate_matches == len(marks)
        assert assessment_trial >= 0
