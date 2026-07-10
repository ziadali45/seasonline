"""Exact tests for attendance forecast."""

import pytest

from seasonline.attendance_forecast import (
    ForecastInput,
    forecast_attendance,
    price_factor_bp,
)
from seasonline.errors import RefusalError

FLAT_WEEK = (0, 0, 0, 0, 0, 0, 0)


def test_factors_multiply_in_declared_order() -> None:
    match = ForecastInput(10_000, 20_000, 2_000, 2_000, opponent_draw_bp=1_000,
                          weather_bp=-500, form_bp=500, weekday=5)
    forecast = forecast_attendance(match)
    # 10000 -> 11000 -> 10450 -> 10973 (half-up) -> 11851 -> 11851.
    assert [step.attendance for step in forecast.steps] == [
        11_000, 10_450, 10_973, 11_851, 11_851]
    assert [step.name for step in forecast.steps] == [
        "opponent_draw", "weather", "form", "day_of_week", "price"]
    assert forecast.expected == 11_851
    assert forecast.turned_away == 0
    assert forecast.low == 10_665
    assert forecast.high == 13_037
    assert forecast.utilisation_bp == 5_925


def test_price_elasticity_exact() -> None:
    dearer = ForecastInput(10_000, 20_000, 2_200, 2_000, weekday=0)
    assert price_factor_bp(dearer) == 9_200
    assert forecast_attendance(dearer, day_of_week_bp=FLAT_WEEK).expected == 9_200
    cheaper = ForecastInput(10_000, 20_000, 1_800, 2_000, weekday=0)
    assert price_factor_bp(cheaper) == 10_800
    assert forecast_attendance(cheaper, day_of_week_bp=FLAT_WEEK).expected == 10_800


def test_price_factor_truncates_toward_zero() -> None:
    up = ForecastInput(10_000, 20_000, 2_001, 2_000)
    down = ForecastInput(10_000, 20_000, 1_999, 2_000)
    assert price_factor_bp(up) == 9_996
    assert price_factor_bp(down) == 10_004


def test_capacity_caps_and_names_turned_away() -> None:
    match = ForecastInput(30_000, 20_000, 2_000, 2_000, weekday=0)
    forecast = forecast_attendance(match, day_of_week_bp=FLAT_WEEK)
    assert forecast.uncapped == 30_000
    assert forecast.expected == 20_000
    assert forecast.turned_away == 10_000
    assert forecast.low == 18_000
    assert forecast.high == 20_000
    assert forecast.utilisation_bp == 10_000


@pytest.mark.parametrize(
    ("match", "code"),
    [(ForecastInput(-1, 100, 100, 100), "attendance_base"),
     (ForecastInput(100, 0, 100, 100), "attendance_capacity"),
     (ForecastInput(100, 100, 0, 100), "attendance_price"),
     (ForecastInput(100, 100, 100, 100, weather_bp=-9_001), "attendance_factor"),
     (ForecastInput(100, 100, 100, 100, weekday=7), "attendance_weekday"),
     (ForecastInput(100, 100, 100, 100, elasticity_bp=1), "attendance_elasticity"),
     (ForecastInput(100, 100, 100, 100, variance_bp=10_001),
      "attendance_variance")],
)
def test_inputs_are_validated(match: ForecastInput, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        forecast_attendance(match)
    assert caught.value.code == code


def test_bad_day_table_refuses() -> None:
    match = ForecastInput(100, 100, 100, 100)
    with pytest.raises(RefusalError) as caught:
        forecast_attendance(match, day_of_week_bp=(0, 0, 0))
    assert caught.value.code == "attendance_day_table"
