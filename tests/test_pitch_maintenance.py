"""Pitch maintenance: growth model, water, aeration, recovery, schedule."""

from seasonline.pitch_maintenance import (
    days_until_mow,
    growth_mm_per_day,
    projected_height_mm,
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
