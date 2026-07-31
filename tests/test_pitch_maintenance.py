"""Pitch maintenance: growth model, water, aeration, recovery, schedule."""

from collections.abc import Callable

import pytest

from seasonline.errors import RefusalError
from seasonline.pitch_maintenance import (
    aeration_due,
    compaction_bp,
    days_until_mow,
    growth_mm_per_day,
    irrigation_mm_7d,
    maintenance_schedule,
    plan_pitch,
    projected_height_mm,
    recovery_days,
    wear_bp,
)


def test_growth_temperature_bands() -> None:
    assert growth_mm_per_day(-3, 20) == 0
    assert growth_mm_per_day(3, 3) == 1
    assert growth_mm_per_day(8, 3) == 2
    assert growth_mm_per_day(15, 3) == 4
    assert growth_mm_per_day(22, 3) == 5
    assert growth_mm_per_day(28, 3) == 3
    assert growth_mm_per_day(35, 3) == 1


def test_growth_rainfall_adjustment() -> None:
    assert growth_mm_per_day(22, 15) == 6
    assert growth_mm_per_day(22, 14) == 5
    assert growth_mm_per_day(28, 0) == 2
    assert growth_mm_per_day(22, 0) == 5


def test_projection_and_days_until_mow() -> None:
    assert projected_height_mm(30, 7, temperature_c=22,
                               rainfall_mm_per_day=3) == 65
    assert days_until_mow(30, 40, temperature_c=22,
                          rainfall_mm_per_day=3) == 2
    assert days_until_mow(31, 40, temperature_c=22,
                          rainfall_mm_per_day=3) == 2
    assert days_until_mow(40, 40, temperature_c=22,
                          rainfall_mm_per_day=3) == 0
    assert days_until_mow(30, 40, temperature_c=-2,
                          rainfall_mm_per_day=3) is None


def test_irrigation_need_net_of_rainfall() -> None:
    assert irrigation_mm_7d(10, temperature_c=22, usage_hours_7d=10) == 20
    assert irrigation_mm_7d(40, temperature_c=18, usage_hours_7d=5) == 0
    assert irrigation_mm_7d(0, temperature_c=28, usage_hours_7d=25) == 40
    assert irrigation_mm_7d(0, temperature_c=2, usage_hours_7d=5) == 15


def test_wear_and_compaction_scales() -> None:
    assert wear_bp(12) == 5_000
    assert wear_bp(24) == 10_000
    assert wear_bp(30) == 10_000
    assert compaction_bp(90, 150) == 5_000
    assert compaction_bp(360, 600) == 10_000
    assert not aeration_due(90, 150)
    assert aeration_due(180, 0)
    assert aeration_due(0, 250)
    assert aeration_due(144, 180)


def test_recovery_days_after_match_load() -> None:
    assert recovery_days(0, rainfall_mm_7d=90, temperature_c=2) == 0
    assert recovery_days(2, rainfall_mm_7d=10, temperature_c=20) == 1
    assert recovery_days(6, rainfall_mm_7d=30, temperature_c=20) == 4
    assert recovery_days(6, rainfall_mm_7d=60, temperature_c=3) == 6
    assert recovery_days(9, rainfall_mm_7d=0, temperature_c=32) == 5


PLAN = {"current_height_mm": 30, "target_height_mm": 25, "mow_at_mm": 40,
        "temperature_c": 22, "rainfall_mm_per_day": 3, "rainfall_mm_7d": 10,
        "usage_hours_7d": 12, "match_hours": 6, "rest_days_since_match": 4,
        "days_since_aeration": 90, "usage_hours_since_aeration": 150}


def test_plan_pitch_judges_whole_state() -> None:
    plan = plan_pitch(**PLAN)
    assert plan.growth_mm_per_day == 5
    assert plan.projected_height_7d_mm == 65
    assert plan.mow_in_days == 2
    assert plan.irrigation_mm_7d == 20
    assert plan.aeration_due is False and plan.compaction_bp == 5_000
    assert plan.wear_bp == 5_000 and plan.recovery_days == 3
    assert plan.playable is True
    resting = plan_pitch(**{**PLAN, "rest_days_since_match": 2})
    assert resting.playable is False
    soaked = plan_pitch(**{**PLAN, "rainfall_mm_7d": 90})
    assert soaked.playable is False and soaked.irrigation_mm_7d == 0


def test_schedule_rests_then_aerates_mows_irrigates() -> None:
    actions = maintenance_schedule(
        14, current_height_mm=30, target_height_mm=25, mow_at_mm=40,
        temperature_c=22, rainfall_mm_per_day=3, weekly_irrigation_mm=20,
        owed_recovery_days=2, aeration_is_due=True)
    assert [(a.day_offset, a.action, a.amount_mm) for a in actions] == [
        (3, "aerate", 0), (3, "mow", 20), (3, "irrigate", 20),
        (6, "mow", 15), (9, "mow", 15), (10, "irrigate", 20),
        (12, "mow", 15)]


@pytest.mark.parametrize("call,code", [
    (lambda: growth_mm_per_day(60, 3), "pitch_temperature"),
    (lambda: growth_mm_per_day(20, -1), "pitch_rainfall"),
    (lambda: projected_height_mm(2, 7, temperature_c=20,
                                 rainfall_mm_per_day=3), "pitch_height"),
    (lambda: irrigation_mm_7d(0, temperature_c=20, usage_hours_7d=99),
     "pitch_usage"),
    (lambda: recovery_days(20, rainfall_mm_7d=0, temperature_c=20),
     "pitch_match_hours"),
    (lambda: compaction_bp(999, 0), "pitch_aeration_age"),
    (lambda: plan_pitch(**{**PLAN, "mow_at_mm": 25}), "pitch_mow_at"),
    (lambda: maintenance_schedule(
        0, current_height_mm=30, target_height_mm=25, mow_at_mm=40,
        temperature_c=22, rainfall_mm_per_day=3, weekly_irrigation_mm=20,
        owed_recovery_days=0, aeration_is_due=False), "pitch_horizon"),
    (lambda: maintenance_schedule(
        7, current_height_mm=30, target_height_mm=25, mow_at_mm=40,
        temperature_c=22, rainfall_mm_per_day=3, weekly_irrigation_mm=99,
        owed_recovery_days=0, aeration_is_due=False), "pitch_irrigation"),
])
def test_pitch_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
