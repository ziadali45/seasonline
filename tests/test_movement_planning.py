"""Exact tests for promotion/relegation plans, reprieves and balance."""

from seasonline.movement_planning import MovementTeam, movement_plan
from tests.factories import assert_refusals


def _table(count: int, withdrawn: tuple[int, ...] = ()) -> list[MovementTeam]:
    return [MovementTeam(index + 1, f"Side{index + 1:02d}", index + 1,
                         (count - index) * 3, index + 1 in withdrawn)
            for index in range(count)]


def test_movement_plan_places_playoff_slots_and_stayers():
    plan = movement_plan(_table(12), promotion_places=2, relegation_places=3,
                         playoff_places=4)  # four playoff slots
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


def test_reprieve_fills_vacancy_from_highest_relegated():
    from seasonline.movement_planning import reprieve_plan

    plan = reprieve_plan(_table(12, withdrawn=(8,)), promotion_places=2,
                         relegation_places=3, playoff_places=4)
    assert (plan.reprieve_withdrawn_ids, plan.reprieve_vacancies) == ((8,), 1)
    assert plan.reprieve_reprieved_ids == (10,)
    assert plan.reprieve_relegated_ids == (11, 12)
    assert plan.reprieve_promoted_ids == (1, 2)
    assert plan.reprieve_unfilled_vacancies == 0
    reasons = {line.fate_team_id: (line.fate, line.fate_reason)
               for line in plan.reprieve_lines}
    assert reasons[8] == ("withdrawn", "withdrew")
    assert reasons[10] == ("stays", "reprieved")


def test_reprieve_promotion_passes_down_and_relegated_withdrawal_no_vacancy():
    from seasonline.movement_planning import reprieve_plan

    plan = reprieve_plan(_table(12, withdrawn=(1, 12)), promotion_places=2,
                         relegation_places=3, playoff_places=4)  # two withdrawals
    assert plan.reprieve_promoted_ids == (2, 3)
    assert plan.reprieve_vacancies == 1
    assert plan.reprieve_reprieved_ids == (10,)  # highest relegated
    assert plan.reprieve_relegated_ids == (11,)
    passed = next(line for line in plan.reprieve_lines if line.fate_team_id == 3)
    assert (passed.fate, passed.fate_reason) == ("promoted",
                                                 "promotion_passed_down")


def test_reprieve_unfilled_when_every_relegated_side_withdraws():
    from seasonline.movement_planning import reprieve_plan

    plan = reprieve_plan(_table(8, withdrawn=(4, 7, 8)), promotion_places=1,
                         relegation_places=2)
    assert (plan.reprieve_vacancies, plan.reprieve_reprieved_ids,
            plan.reprieve_unfilled_vacancies) == (1, (), 1)
    assert plan.reprieve_relegated_ids == ()


def test_tier_balance_verdicts_and_headroom():
    from seasonline.movement_planning import tier_balance

    exact = tier_balance(2, current_size=12, arriving=3, departing=3,
                         capacity=12)
    assert (exact.balance_next_size, exact.balance_headroom,
            exact.balance_verdict) == (12, 0, "exact")
    over = tier_balance(1, current_size=12, arriving=4, departing=2, capacity=12)
    assert (over.balance_next_size, over.balance_headroom,
            over.balance_verdict) == (14, -2, "over_capacity")
    thin = tier_balance(3, current_size=12, arriving=0, departing=7, capacity=12)
    assert (thin.balance_next_size, thin.balance_verdict) == (5, "underfilled")
    fine = tier_balance(3, current_size=12, arriving=1, departing=3, capacity=12)
    assert (fine.balance_next_size, fine.balance_verdict) == (10,
                                                              "within_capacity")
    assert_refusals([("movement_balance_departures", lambda: tier_balance(
                         1, current_size=4, arriving=0, departing=5, capacity=12)),
                     ("movement_balance_capacity", lambda: tier_balance(
                         1, current_size=4, arriving=0, departing=0, capacity=0))])


def test_composition_preview_stayers_arrivals_departures():
    from seasonline.movement_planning import composition_preview

    plan = movement_plan(_table(8), promotion_places=1, relegation_places=2,
                         playoff_places=2)
    preview = composition_preview(plan, arriving_names=("Newtown", "Oldham"))
    assert preview.composition_staying_names == ("Side04", "Side05", "Side06")
    assert preview.composition_departing_names == (
        "Side01", "Side02", "Side03", "Side07", "Side08")
    assert preview.composition_next_names == (
        "Side04", "Side05", "Side06", "Newtown", "Oldham")
    assert preview.composition_next_size == 5
    assert_refusals([("movement_arriving_stays",
                      lambda: composition_preview(plan,
                                                  arriving_names=("Side04",))),
                     ("movement_arriving_duplicate",
                      lambda: composition_preview(
                          plan, arriving_names=("Newtown", "Newtown")))])


def test_promotion_playoff_ties_seed_strongest_against_weakest():
    from seasonline.movement_planning import promotion_playoff_ties

    ties = promotion_playoff_ties(_table(12), promotion_places=2,
                                  playoff_places=4)
    assert [(tie.playoff_home_position, tie.playoff_away_position,
             tie.playoff_second_leg_host_id) for tie in ties] == [
        (6, 3, 3), (5, 4, 4)]
    assert ties[0].playoff_home_name == "Side06"
    assert_refusals([("movement_playoff_shape", lambda: promotion_playoff_ties(
                         _table(12), promotion_places=2, playoff_places=3)),
                     ("movement_playoff_withdrawn",
                      lambda: promotion_playoff_ties(
                          _table(12, withdrawn=(4,)), promotion_places=2, playoff_places=4)),
                     ("movement_playoff_slots", lambda: promotion_playoff_ties(
                         _table(5), promotion_places=2, playoff_places=4))])  # past end


def test_reprieve_property_every_team_has_exactly_one_fate():
    from seasonline.movement_planning import reprieve_plan

    for withdrawn in ((), (1,), (6,), (11, 12), (2, 7, 12)):
        plan = reprieve_plan(_table(12, withdrawn=withdrawn),
                             promotion_places=2, relegation_places=3,
                             playoff_places=4)
        fates = [line.fate for line in plan.reprieve_lines]
        assert len(fates) == 12
        assert fates.count("withdrawn") == len(withdrawn)
        assert len(plan.reprieve_promoted_ids) == 2
        assert (len(plan.reprieve_reprieved_ids)
                + plan.reprieve_unfilled_vacancies
                == plan.reprieve_vacancies)
