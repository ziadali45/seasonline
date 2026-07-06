"""Exact tests for referee assignment."""

from datetime import date

import pytest

from seasonline.errors import RefusalError
from seasonline.referee_assignment import (
    DistanceLeg,
    Fixture,
    Official,
    assign_officials,
    assignment_cost,
    eligible_officials,
    travel_metres,
)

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


def test_cost_charges_surplus_grade() -> None:
    fixture = Fixture("f1", SAT, 5, "North")
    assert assignment_cost(ADA, fixture, LEGS) == 0
    # Ben travels 12 km and wastes two grades at 5 km each.
    assert assignment_cost(BEN, fixture, LEGS) == 22_000
    assert assignment_cost(BEN, fixture, LEGS, grade_waste_metres=0) == 12_000


def test_cost_refuses_undergraded_official() -> None:
    with pytest.raises(RefusalError) as caught:
        assignment_cost(ADA, Fixture("f1", SAT, 6, "North"), LEGS)
    assert caught.value.code == "referee_undergraded"


def test_eligible_orders_by_cost_and_skips_unavailable() -> None:
    fixture = Fixture("f1", SAT, 5, "North")
    assert eligible_officials(fixture, (BEN, CY, ADA), LEGS) == ("ada", "ben")
    sunday = Fixture("f2", SUN, 5, "South")
    # Ada and Ben both cost 40 km; the id breaks the tie.
    assert eligible_officials(sunday, (ADA, BEN, CY), LEGS) == ("cy", "ada", "ben")


def test_assign_covers_scarcest_fixture_first() -> None:
    # Only Ben (grade 7) can take the senior fixture; a naive order
    # would spend him on the junior fixture at his home town.
    fixtures = (Fixture("junior", SAT, 5, "East"),
                Fixture("senior", SAT, 7, "North"))
    plan = assign_officials((ADA, BEN, CY), fixtures, LEGS)
    by_id = {row.fixture_id: row.official_id for row in plan.assignments}
    assert by_id == {"junior": "ada", "senior": "ben"}
    # Ada: 12 km + 0 surplus; Ben: 12 km + 0 surplus.
    assert plan.total_travel_metres == 24_000
    assert plan.total_cost_metres == 24_000
    assert plan.minimum_rest_days is None


def test_assign_respects_weekly_cap_and_rest_days() -> None:
    capped = Official("ada", 5, "North", max_matches_per_week=1)
    fixtures = (Fixture("f1", SAT, 5, "North"), Fixture("f2", SUN, 5, "North"),
                Fixture("f3", date(2026, 12, 12), 5, "North"))
    plan = assign_officials((capped, BEN), fixtures, LEGS)
    assert [row.official_id for row in plan.assignments] == ["ada", "ben", "ada"]
    assert plan.minimum_rest_days == 7


def test_assign_refuses_uncoverable_fixture() -> None:
    with pytest.raises(RefusalError) as caught:
        assign_officials((ADA,), (Fixture("f1", SAT, 7, "North"),), LEGS)
    assert caught.value.code == "referee_unassignable"
    assert "f1" in caught.value.message


def test_swap_improvement_beats_greedy() -> None:
    # Greedy fills the scarce senior fixture (East) with Xena for
    # 12 km, leaving the North fixture to a 40 km traveller: 52 km.
    # Swapping puts Xena at home in North and Yuri on the senior
    # fixture for 30 km; with Xena's two surplus grades on the
            # junior fixture the improved total cost is 40 km.
    xena = Official("xena", 7, "North")
    yuri = Official("yuri", 7, "South")
    zed = Official("zed", 5, "South")
    fixtures = (Fixture("senior", SAT, 7, "East"),
                Fixture("junior", SAT, 5, "North"))
    plan = assign_officials((xena, yuri, zed), fixtures, LEGS)
    by_id = {row.fixture_id: row.official_id for row in plan.assignments}
    assert by_id == {"senior": "yuri", "junior": "xena"}
    assert plan.total_travel_metres == 30_000
    assert plan.total_cost_metres == 40_000


def test_same_day_clash_refuses_when_pool_too_small() -> None:
    fixtures = (Fixture("f1", SAT, 5, "North"), Fixture("f2", SAT, 5, "North"))
    with pytest.raises(RefusalError) as caught:
        assign_officials((ADA,), fixtures, LEGS)
    assert caught.value.code == "referee_unassignable"
