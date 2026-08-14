"""Media rights: exact pool split, merit ladder, parachute ladder."""

import pytest

from seasonline.errors import RefusalError
from seasonline.media_rights import (
    ClubRights,
    distribute_rights,
    rights_ratio,
    solidarity_payment,
)

CLUBS = (ClubRights(1, 1, 20), ClubRights(2, 2, 10),
         ClubRights(3, 3, 5), ClubRights(4, 4, 5))


def test_split_sums_to_pool_exactly() -> None:
    splits = distribute_rights(1_000_001, CLUBS)
    assert sum(split.total_cents for split in splits) == 1_000_001
    for split in splits:
        assert split.total_cents == (split.equal_cents + split.merit_cents
                                     + split.facility_cents)
    assert splits[0].merit_cents > splits[3].merit_cents
    assert abs(splits[0].facility_cents - 2 * splits[1].facility_cents) <= 1
    assert rights_ratio(splits) > 10_000


def test_equal_only_split() -> None:
    splits = distribute_rights(400_000, CLUBS, equal_bp=10_000,
                               merit_bp=0, facility_bp=0)
    assert [split.total_cents for split in splits] == [100_000] * 4
    assert rights_ratio(splits) == 10_000


def test_rights_refusals() -> None:
    with pytest.raises(RefusalError) as caught:
        distribute_rights(100, CLUBS, equal_bp=5_000, merit_bp=2_500,
                          facility_bp=2_000)
    assert caught.value.code == "rights_split_sum"
    with pytest.raises(RefusalError) as caught:
        distribute_rights(100, (ClubRights(1, 1, 0), ClubRights(2, 1, 0)))
    assert caught.value.code == "rights_positions"
    with pytest.raises(RefusalError):
        distribute_rights(0, CLUBS)


def test_solidarity_ladder() -> None:
    ladder = (5_500, 4_500, 2_000)
    assert solidarity_payment(10_000_000, relegated=3, seasons_since=1,
                              parachute_bp=ladder) == (1_833_333,) * 3
    assert solidarity_payment(10_000_000, relegated=2, seasons_since=4,
                              parachute_bp=ladder) == (0, 0)
    with pytest.raises(RefusalError) as caught:
        solidarity_payment(10_000_000, relegated=2, seasons_since=1,
                           parachute_bp=(2_000, 5_500))
    assert caught.value.code == "rights_parachute_order"


def test_more_rights_refusals() -> None:
    with pytest.raises(RefusalError):
        distribute_rights(100, ())
    with pytest.raises(RefusalError):
        distribute_rights(100, CLUBS, equal_bp=-1, merit_bp=5_001,
                          facility_bp=5_000)
    with pytest.raises(RefusalError):
        distribute_rights(100, (ClubRights(1, 1, 0), ClubRights(1, 2, 0)))
    with pytest.raises(RefusalError):
        distribute_rights(100, (ClubRights(1, 1, -1),))
    with pytest.raises(RefusalError):
        distribute_rights(100, (ClubRights(1, 1, 0),))
    with pytest.raises(RefusalError):
        solidarity_payment(0, relegated=1, seasons_since=1,
                           parachute_bp=(5_000,))
    with pytest.raises(RefusalError):
        solidarity_payment(100, relegated=1, seasons_since=0,
                           parachute_bp=(5_000,))
    with pytest.raises(RefusalError):
        solidarity_payment(100, relegated=1, seasons_since=1,
                           parachute_bp=())
    with pytest.raises(RefusalError):
        rights_ratio(())
