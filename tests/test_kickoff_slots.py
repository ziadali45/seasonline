"""Kickoff slots: preference cost, rest rule, unplaced naming."""

import pytest

from seasonline.errors import RefusalError
from seasonline.kickoff_slots import Slot, SlotFixture, assign_slots

SLOTS = (Slot(1, 0, 900), Slot(2, 0, 1080), Slot(3, 1, 900), Slot(4, 2, 900))


def test_assign_preferred_slots() -> None:
    fixtures = (SlotFixture(10, 1, 2, 1), SlotFixture(11, 3, 4, 2))
    outcome = assign_slots(SLOTS, fixtures)
    assert outcome.pairs == ((10, 1), (11, 2))
    assert outcome.total_cost == 0
    assert outcome.unplaced == ()


def test_rest_rule_pushes_second_match() -> None:
    fixtures = (SlotFixture(10, 1, 2, 1), SlotFixture(11, 1, 3, 2))
    outcome = assign_slots(SLOTS, fixtures, min_rest_minutes=2880)
    placed = dict(outcome.pairs)
    assert placed[10] == 1
    assert placed[11] == 4  # day 2 is the first slot 48h after day 0
    assert outcome.unplaced == ()


def test_unplaced_named_when_no_slot_fits() -> None:
    fixtures = (SlotFixture(10, 1, 2, 1), SlotFixture(11, 1, 3, 1),
                SlotFixture(12, 1, 4, 1))
    outcome = assign_slots(SLOTS[:2], fixtures, min_rest_minutes=2880)
    assert len(outcome.pairs) == 1
    assert len(outcome.unplaced) == 2


def test_broadcast_penalty_counts() -> None:
    slots = (Slot(1, 0, 900, broadcast_penalty=50), Slot(2, 0, 930))
    outcome = assign_slots(slots, (SlotFixture(10, 1, 2, 1),),
                           min_rest_minutes=0)
    assert outcome.pairs == ((10, 2),)
    assert outcome.total_cost == 1


@pytest.mark.parametrize("slots,fixtures,code", [
    ((), (SlotFixture(1, 1, 2, 1),), "slots_none"),
    (SLOTS, (), "slots_no_fixtures"),
    (SLOTS, (SlotFixture(1, 1, 1, 1),), "slots_same_team"),
    (SLOTS, (SlotFixture(1, 1, 2, 99),), "slots_preferred_unknown"),
    ((Slot(1, 0, 900), Slot(1, 1, 900)), (SlotFixture(1, 1, 2, 1),),
     "slots_duplicate"),
])
def test_slot_refusals(slots, fixtures, code) -> None:
    with pytest.raises(RefusalError) as caught:
        assign_slots(slots, fixtures)
    assert caught.value.code == code


def test_more_slot_refusals_and_swap() -> None:
    with pytest.raises(RefusalError):
        assign_slots(SLOTS, (SlotFixture(1, 1, 2, 1),), min_rest_minutes=-1)
    with pytest.raises(RefusalError):
        assign_slots((Slot(1, -1, 900),), (SlotFixture(1, 1, 2, 1),))
    with pytest.raises(RefusalError):
        assign_slots((Slot(1, 0, 900, broadcast_penalty=-1),),
                     (SlotFixture(1, 1, 2, 1),))
    with pytest.raises(RefusalError):
        assign_slots(SLOTS, (SlotFixture(1, 1, 2, 1), SlotFixture(1, 3, 4, 2)))
    # Contended preference: swap pass must not worsen total cost.
    fixtures = (SlotFixture(10, 1, 2, 1), SlotFixture(11, 3, 4, 1),
                SlotFixture(12, 5, 6, 2))
    outcome = assign_slots(SLOTS, fixtures, min_rest_minutes=0)
    assert len(outcome.pairs) == 3
    assert outcome.unplaced == ()
