"""Exact tests for referee assignment."""

from datetime import date

import pytest

from seasonline.errors import RefusalError
from seasonline.referee_assignment import DistanceLeg, Fixture, Official, travel_metres

SAT = date(2026, 12, 5)
SUN = date(2026, 12, 6)
LEGS = (DistanceLeg("North", "South", 40_000),
        DistanceLeg("North", "East", 12_000),
        DistanceLeg("East", "South", 30_000))
ADA = Official("ada", 5, "North")
BEN = Official("ben", 7, "East")
CY = Official("cy", 5, "South", unavailable_dates=(SAT,))


def test_travel_is_symmetric_and_zero_at_home() -> None:
    assert travel_metres(ADA, Fixture("f1", SAT, 5, "South"), LEGS) == 40_000
    assert travel_metres(CY, Fixture("f1", SUN, 5, "North"), LEGS) == 40_000
    assert travel_metres(ADA, Fixture("f1", SAT, 5, "North"), LEGS) == 0


def test_missing_distance_refuses() -> None:
    with pytest.raises(RefusalError) as caught:
        travel_metres(ADA, Fixture("f1", SAT, 5, "West"), LEGS)
    assert caught.value.code == "referee_distance_missing"


def test_duplicate_leg_refuses_even_reversed() -> None:
    legs = (*LEGS, DistanceLeg("South", "North", 41_000))
    with pytest.raises(RefusalError) as caught:
        travel_metres(ADA, Fixture("f1", SAT, 5, "South"), legs)
    assert caught.value.code == "referee_duplicate_leg"


@pytest.mark.parametrize(
    ("official", "code"),
    [(Official("x", 0, "North"), "referee_grade"),
     (Official("x", 11, "North"), "referee_grade"),
     (Official("x", 5, " "), "referee_blank_official"),
     (Official("x", 5, "North", max_matches_per_week=0), "referee_weekly_cap"),
     (Official("x", 5, "North", unavailable_dates=(SAT, SAT)),
      "referee_duplicate_unavailable")],
)
def test_official_declarations_are_validated(official: Official, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        travel_metres(official, Fixture("f1", SAT, 5, "North"), LEGS)
    assert caught.value.code == code
