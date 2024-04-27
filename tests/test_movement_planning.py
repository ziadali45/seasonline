"""Exact tests for promotion/relegation plans, reprieves and balance."""

from seasonline.movement_planning import MovementTeam, movement_plan
from tests.factories import assert_refusals


def _table(count: int, withdrawn: tuple[int, ...] = ()) -> list[MovementTeam]:
    return [MovementTeam(index + 1, f"Side{index + 1:02d}", index + 1,
                         (count - index) * 3, index + 1 in withdrawn)
            for index in range(count)]


def test_movement_plan_places_playoff_slots_and_stayers():
    plan = movement_plan(_table(12), promotion_places=2, relegation_places=3,
                         playoff_places=4)
    assert plan.plan_promoted_ids == (1, 2)
    assert plan.plan_playoff_ids == (3, 4, 5, 6)
    assert plan.plan_relegated_ids == (10, 11, 12)
    assert plan.plan_staying_ids == (7, 8, 9)
    assert plan.plan_complete is True
    reasons = {line.fate_team_id: line.fate_reason for line in plan.plan_lines}
    assert (reasons[1], reasons[4], reasons[8], reasons[12]) == (
        "top_2", "playoff_slot_2", "mid_table", "bottom_3")
    preview = movement_plan(_table(6), promotion_places=1, relegation_places=1,
                            complete=False)
    assert preview.plan_complete is False
    assert (preview.plan_promoted_ids, preview.plan_relegated_ids) == ((1,), (6,))


def test_movement_plan_zero_places_and_partition_property():
    plan = movement_plan(_table(5), promotion_places=0, relegation_places=0)
    assert plan.plan_staying_ids == (1, 2, 3, 4, 5)
    for size in range(6, 21):
        shaped = movement_plan(_table(size), promotion_places=1,
                               relegation_places=2, playoff_places=2)
        every = (shaped.plan_promoted_ids + shaped.plan_playoff_ids
                 + shaped.plan_staying_ids + shaped.plan_relegated_ids)
        assert sorted(every) == list(range(1, size + 1))


def test_movement_plan_refusals_are_typed():
    assert_refusals([("movement_table_empty",
                      lambda: movement_plan([], promotion_places=1,
                                            relegation_places=1)),
                     ("movement_places_cover_table",
                      lambda: movement_plan(_table(4), promotion_places=2,
                                            relegation_places=2)),
                     ("movement_playoff_single",
                      lambda: movement_plan(_table(8), promotion_places=1,
                                            relegation_places=1,
                                            playoff_places=1)),
                     ("movement_promotion_places",
                      lambda: movement_plan(_table(8), promotion_places=-1, relegation_places=1)),
                     ("movement_positions", lambda: movement_plan(
                         [MovementTeam(1, "A", 1, 9), MovementTeam(2, "B", 3, 4)],
                         promotion_places=0, relegation_places=0)),
                     ("movement_team_duplicate", lambda: movement_plan(
                         [MovementTeam(1, "A", 1, 9), MovementTeam(1, "B", 2, 4)],
                         promotion_places=0, relegation_places=0))])
