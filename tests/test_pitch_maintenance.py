"""Pitch maintenance: growth model, water, aeration, recovery, schedule."""

from seasonline.pitch_maintenance import (
    aeration_due,
    compaction_bp,
    days_until_mow,
    growth_mm_per_day,
    irrigation_mm_7d,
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
