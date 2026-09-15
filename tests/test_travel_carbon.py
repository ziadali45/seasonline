"""Travel carbon: exact grams, mode split, switch planning."""

import pytest

from seasonline.errors import RefusalError
from seasonline.travel_carbon import (
    Trip,
    offset_cost_cents,
    plan_reductions,
    season_total,
    trip_grams,
)

TRIPS = (Trip(1, 200, "coach", 25, 240), Trip(2, 600, "flight", 25, 90),
         Trip(3, 150, "rail", 25, 150))


def test_trip_grams_exact() -> None:
    assert trip_grams(TRIPS[0]) == 200 * 25 * 27
    assert trip_grams(TRIPS[1], {"flight": 200}) == 600 * 25 * 200
    with pytest.raises(RefusalError) as caught:
        trip_grams(Trip(9, 100, "hovercraft", 10, 60))
    assert caught.value.code == "carbon_mode_unknown"


def test_season_total_split_and_heaviest() -> None:
    outcome = season_total(TRIPS)
    assert outcome["total_grams"] == 135_000 + 3_825_000 + 52_500
    assert outcome["heaviest_trip_id"] == 2
    assert outcome["per_mode_grams"]["rail"] == 52_500
    with pytest.raises(RefusalError):
        season_total(())


def test_plan_reductions_budget() -> None:
    alternatives = {
        2: (Trip(2, 600, "rail", 25, 420), Trip(2, 600, "coach", 25, 600)),
        1: (Trip(1, 200, "rail", 25, 300),),
    }
    plan = plan_reductions(TRIPS, alternatives=alternatives,
                           max_added_minutes=400)
    assert [option.trip_id for option in plan] == [2, 1]
    assert plan[0].to_mode == "rail"
    assert plan[0].saved_grams == 600 * 25 * (255 - 14)
    tight = plan_reductions(TRIPS, alternatives=alternatives,
                            max_added_minutes=100)
    assert [option.trip_id for option in tight] == [1]


def test_offset_cost_rounds_up() -> None:
    assert offset_cost_cents(1_000_000, cents_per_tonne=2500) == 2500
    assert offset_cost_cents(1, cents_per_tonne=2500) == 1
    assert offset_cost_cents(0, cents_per_tonne=2500) == 0
