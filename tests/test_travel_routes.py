"""Route planning: exact tours, 2-opt improvement, refusals."""

import pytest

from seasonline.errors import RefusalError
from seasonline.travel_routes import tour_distance

# Square: home 1, venues 2/3/4; sides 100, diagonals 141.
SQUARE = ((1, 2, 100), (2, 3, 100), (3, 4, 100), (4, 1, 100),
          (1, 3, 141), (2, 4, 141))


def test_tour_distance_exact() -> None:
    assert tour_distance((1, 2, 3, 4), SQUARE) == 400
    assert tour_distance((1, 3, 2, 4), SQUARE) == 141 + 100 + 141 + 100


@pytest.mark.parametrize("order,distances,code", [
    ((1,), SQUARE, "route_no_venues"),
    ((1, 2, 2), SQUARE, "route_duplicate_venue"),
    ((1, 9), SQUARE, "route_missing_leg"),
    ((1, 2), ((1, 2, 100), (2, 1, 90)), "route_asymmetric"),
    ((1, 2), ((1, 1, 100),), "route_self_leg"),
    ((1, 2), ((1, 2, 0),), "route_distance"),
])
def test_route_refusals(order, distances, code) -> None:
    with pytest.raises(RefusalError) as caught:
        tour_distance(order, distances)
    assert caught.value.code == code


def test_plan_tour_square() -> None:
    from seasonline.travel_routes import plan_tour, split_tour, tour_saving

    tour = plan_tour(1, (3, 2, 4), SQUARE)
    assert tour.total_metres == 400
    assert tour.order[0] == 1 and sorted(tour.order) == [1, 2, 3, 4]
    assert tour.longest_leg_metres == 100
    assert tour_saving(1, (3, 2, 4), SQUARE) == 82
    days = split_tour(tour, 250)
    assert [len(day) for day in days] == [3, 3]
    with pytest.raises(RefusalError) as caught:
        split_tour(tour, 99)
    assert caught.value.code == "route_leg_too_long"


def test_plan_tour_refusals() -> None:
    from seasonline.travel_routes import plan_tour

    for venues, code in (((), "route_no_venues"), ((1, 2), "route_home_in_venues"),
                         ((2, 2), "route_duplicate_venue")):
        with pytest.raises(RefusalError) as caught:
            plan_tour(1, venues, SQUARE)
        assert caught.value.code == code


def test_two_opt_beats_nearest_neighbour() -> None:
    from seasonline.travel_routes import plan_tour

    # Greedy from home picks 2 then 3, stranding the long 3->4 leg;
    # 2-opt reversal finds the shorter perimeter order.
    distances = ((1, 2, 10), (1, 3, 15), (1, 4, 30),
                 (2, 3, 10), (2, 4, 15), (3, 4, 40))
    tour = plan_tour(1, (2, 3, 4), distances)
    assert tour.total_metres == 15 + 10 + 15 + 30
    assert tour.order == (1, 3, 2, 4)
