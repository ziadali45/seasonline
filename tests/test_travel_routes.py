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
