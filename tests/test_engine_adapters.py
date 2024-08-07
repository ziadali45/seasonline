"""Live adapters: engines fed from stored rows, exact verdicts out."""

from __future__ import annotations

from seasonline import engine_adapters
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    assert_refusals,
    record_payment,
    refused,
    void_invoice,
)


def _aggregate(repo: Repository, team_a: str = "Alpha",
               team_b: str = "Beta", **scores: int) -> dict:
    return engine_adapters.bracket_aggregate(repo, team_a, team_b, **scores)


def _team(projection: dict, name: str) -> dict:
    return next(row for row in projection["teams"] if row["team"] == name)


def test_division_projection_on_demo(repo: Repository, demo: dict) -> None:
    demo_projection = engine_adapters.division_projection(
        repo, 1, as_of="2026-09-30", top_n=1)
    assert demo_projection["fixtures_remaining"] == 4
    assert demo_projection["promotion_places"] == 0
    assert demo_projection["relegation_places"] == 1
    leader = _team(demo_projection, "Eastvale Rovers")
    assert (leader["position"], leader["points"], leader["played"]) == (1, 3, 1)
    assert (leader["remaining"], leader["minimum_points"],
            leader["maximum_points"]) == (2, 3, 9)
    assert (leader["best_possible_position"],
            leader["worst_possible_position"],
            leader["position_locked"]) == (1, 4, False)
    assert leader["clinched_top_n"] is False
    assert leader["eliminated_top_n"] is False
    assert leader["threats"] == ["Northgate United", "Southport Athletic",
                                 "Westfield Town"]
    assert leader["guaranteed_ahead"] == []
    assert (leader["magic_number"], leader["magic_achievable"]) == (5, True)
    assert leader["champion_clinched"] is None  # no promotion zone defined
    assert leader["run_in_average_points"] == "1"
    assert leader["hardest_opponent"] == "Northgate United"
    chaser = _team(demo_projection, "Northgate United")
    assert (chaser["maximum_points"], chaser["magic_number"],
            chaser["magic_achievable"]) == (7, 9, False)
    assert chaser["run_in_average_points"] == "3/2"
    assert chaser["easiest_opponent"] == "Westfield Town"
    bottom = _team(demo_projection, "Westfield Town")
    assert (bottom["points"], bottom["minimum_points"],
            bottom["maximum_points"], bottom["magic_number"]) == (0, 0, 6, 10)
    # Nobody has sealed or lost the title race yet: all four sides
    # are alive, no position is locked, and only the leader's magic
    # number is still achievable.
    assert demo_projection["summary"] == {
        "teams": 4, "clinched_top_n": 0, "eliminated_top_n": 0,
        "alive_for_top_n": 4,
        "alive_teams": ["Eastvale Rovers", "Northgate United",
                        "Southport Athletic", "Westfield Town"],
        "positions_locked": 0, "locked_teams": [],
        "title_race": "open", "magic_numbers_achievable": 1,
        "zones_defined": False, "promotion_clinched": None,
        "promotion_eliminated": None, "relegation_certain": None,
        "relegation_avoided": None}


def test_division_projection_zone_verdicts_when_zones_defined(
        repo: Repository, demo: dict) -> None:
    repo.update("division", 1, {"promotion_places": 1}, actor=ACTOR, at=AT)
    zoned_projection = engine_adapters.division_projection(
        repo, 1, as_of="2026-09-30", top_n=2)
    leader = _team(zoned_projection, "Eastvale Rovers")
    assert leader["champion_clinched"] is False
    assert leader["promotion_clinched"] is False
    assert leader["promotion_eliminated"] is False
    assert leader["relegation_certain"] is False
    assert leader["relegation_avoided"] is False
    assert (leader["best_possible_position"],
            leader["worst_possible_position"],
            leader["position_locked"]) == (1, 4, False)
    assert leader["clinched_top_n"] is False  # three threats, two places
    # With both zones defined the summary counts zone certainty
    # explicitly: nobody is promoted, eliminated, relegated or safe
    # yet, and the top-two race is still open for every side.
    zone_summary = zoned_projection["summary"]
    assert (zone_summary["zones_defined"],
            zone_summary["promotion_clinched"],
            zone_summary["promotion_eliminated"],
            zone_summary["relegation_certain"],
            zone_summary["relegation_avoided"]) == (True, 0, 0, 0, 0)
    assert (zone_summary["alive_for_top_n"],
            zone_summary["title_race"]) == (4, "open")


def test_division_projection_refusals(repo: Repository, demo: dict) -> None:
    assert_refusals([("proj_top_n_range", lambda: engine_adapters.division_projection(
            repo, 1, as_of="2026-09-30", top_n=5)),
        ("date_format", lambda: engine_adapters.division_projection(
            repo, 1, as_of="30/09/2026", top_n=1)),], InputError)
    empty = repo.create("division", {"season_id": demo["season_id"],
                                     "name": "Empty Division", "tier": 2}, actor=ACTOR, at=AT)
    with refused("projection_no_teams"):
        engine_adapters.division_projection(repo, int(empty["id"]),
                                            as_of="2026-09-30", top_n=1)


def test_case_tariff_quotes(repo: Repository) -> None:
    repeat = engine_adapters.case_tariff(repo, "violent-conduct",
                                         prior_count=1)
    assert repeat["offence"] == "violent_conduct"
    assert repeat["adjustment"] == "repeat_escalation"
    assert repeat["base"] == {"matches": 3, "fine_cents": 15000, "points": 0}
    assert repeat["adjusted"] == {"matches": 4, "fine_cents": 22500,
                                  "points": 0, "multiplier_bp": 15000,
                                  "prior_count": 1}
    assert "match_fixing" in repeat["known_offences"]
    aggravated = engine_adapters.case_tariff(repo, "dissent",
                                             aggravating_bp=5000)
    assert aggravated["adjustment"] == "factors"
    assert aggravated["adjusted"]["matches"] == 2
    assert aggravated["adjusted"]["fine_cents"] == 3750
    mitigated = engine_adapters.case_tariff(repo, "violent_conduct",
                                            mitigating_bp=5000)
    assert mitigated["adjusted"]["matches"] == 2
    assert mitigated["adjusted"]["fine_cents"] == 7500
    points = engine_adapters.case_tariff(repo, "ineligible_player",
                                         prior_count=2)
    assert points["adjusted"]["points"] == 5
    assert points["adjusted"]["fine_cents"] == 100000


def test_case_tariff_refusals(repo: Repository) -> None:
    with refused("tariff_adjustment_conflict", InputError):
        engine_adapters.case_tariff(repo, "dissent", prior_count=1,
                                    aggravating_bp=1000)
    with refused("unknown_offence", InputError):
        engine_adapters.case_tariff(repo, "time_wasting")
    with refused("invalid_prior_count", InputError):
        engine_adapters.case_tariff(repo, "dissent", prior_count=21)


def test_bracket_aggregate_away_goals_and_ladder(repo: Repository) -> None:
    away = _aggregate(repo, first_leg_a_goals=1, first_leg_b_goals=0,
        second_leg_a_goals=1, second_leg_b_goals=2)
    assert (away["winner"], away["decided_by"]) == ("Alpha", "away_goals")
    assert (away["team_a_goals"], away["team_b_goals"]) == (2, 2)
    assert (away["away_goals_a"], away["away_goals_b"]) == (1, 0)
    assert away["comeback"] is None
    extra = _aggregate(repo, first_leg_a_goals=1, first_leg_b_goals=0,
        second_leg_a_goals=0, second_leg_b_goals=1,
        extra_time_a_goals=1, extra_time_b_goals=1)
    assert extra["winner"] == "Alpha"
    assert extra["decided_by"] == "away_goals_after_extra_time"
    shootout = _aggregate(repo, first_leg_a_goals=0, first_leg_b_goals=0,
        second_leg_a_goals=0, second_leg_b_goals=0,
        extra_time_a_goals=0, extra_time_b_goals=0,
        penalties_a_goals=4, penalties_b_goals=2)
    assert (shootout["winner"], shootout["decided_by"]) == ("Alpha",
                                                            "penalties")
    single = _aggregate(repo, first_leg_a_goals=2, first_leg_b_goals=2)
    assert single["winner"] is None
    assert single["next_step"] == "extra_time"


def test_bracket_aggregate_comeback_table(repo: Repository) -> None:
    verdict = _aggregate(repo, first_leg_a_goals=0, first_leg_b_goals=2)
    comeback = verdict["comeback"]
    assert comeback["team"] == "Alpha"
    assert comeback["aggregate_deficit"] == 2
    assert comeback["already_level_or_ahead"] is False
    assert comeback["scenarios"] == [
        {"opponent_goals": 0, "goals_for_extra_time": 2, "goals_to_win": 3},
        {"opponent_goals": 1, "goals_for_extra_time": None,
         "goals_to_win": 3},
        {"opponent_goals": 2, "goals_for_extra_time": None,
         "goals_to_win": 4},
        {"opponent_goals": 3, "goals_for_extra_time": None,
         "goals_to_win": 5},
    ]


def test_bracket_aggregate_refusals(repo: Repository) -> None:
    with refused("second_leg_pair", InputError):
        _aggregate(repo, first_leg_a_goals=1, first_leg_b_goals=0,
            second_leg_a_goals=1)
    with refused("extra_time_pair", InputError):
        _aggregate(repo, first_leg_a_goals=0, first_leg_b_goals=0,
            extra_time_b_goals=1)
    with refused("tiebreak_not_needed", InputError):
        _aggregate(repo, first_leg_a_goals=3, first_leg_b_goals=0,
            penalties_a_goals=4, penalties_b_goals=2)
    with refused("tie_same_team", InputError):
        _aggregate(repo, "Alpha", "Alpha", first_leg_a_goals=1,
                   first_leg_b_goals=1)


def test_invoice_instalment_plan_on_demo(repo: Repository, demo: dict) -> None:
    plan = engine_adapters.invoice_instalment_plan(
        repo, 1, count=4, first_due="2026-09-15")
    assert plan["balance_cents"] == 50000
    assert plan["total_cents"] == 50000
    assert plan["instalments"] == [
        {"number": 1, "due_on": "2026-09-15", "amount_cents": 12500},
        {"number": 2, "due_on": "2026-10-15", "amount_cents": 12500},
        {"number": 3, "due_on": "2026-11-15", "amount_cents": 12500},
        {"number": 4, "due_on": "2026-12-15", "amount_cents": 12500},
    ]
    uplifted = engine_adapters.invoice_instalment_plan(
        repo, 1, count=3, first_due="2026-01-31", first_uplift=5000)
    assert [(row["due_on"], row["amount_cents"])
            for row in uplifted["instalments"]] == [
        ("2026-01-31", 21667), ("2026-02-28", 14167), ("2026-03-31", 14166)]
    weekly = engine_adapters.invoice_instalment_plan(
        repo, 1, count=2, first_due="2026-09-05", cadence="weekly")
    assert [row["due_on"] for row in weekly["instalments"]] == [
        "2026-09-05", "2026-09-12"]


def test_invoice_instalment_plan_refusals(repo: Repository, demo: dict) -> None:
    with refused("not_found"):
        engine_adapters.invoice_instalment_plan(repo, 999, count=2,
                                                first_due="2026-09-15")
    assert_refusals([("plan_count", lambda: engine_adapters.invoice_instalment_plan(
            repo, 1, count=0, first_due="2026-09-15")),
        ("date_format", lambda: engine_adapters.invoice_instalment_plan(
            repo, 1, count=2, first_due="15/09/2026")),], InputError)
    void_invoice(repo, {"id": 2}, "issued in error")
    with refused("invoice_not_open"):
        engine_adapters.invoice_instalment_plan(repo, 2, count=2,
                                                first_due="2026-09-15")
    record_payment(repo, 50000, received_on="2026-09-01", invoice_id=1)
    with refused("invoice_no_balance"):
        engine_adapters.invoice_instalment_plan(repo, 1, count=2,
                                                first_due="2026-09-15")


def test_zone_counts_are_null_when_zones_undefined(repo, setup4) -> None:
    from tests.factories import division_id

    unzoned_projection = engine_adapters.division_projection(
        repo, division_id=division_id(setup4), as_of="2026-09-06", top_n=2)
    summary = unzoned_projection["summary"]
    assert summary["zones_defined"] is False
    assert summary["promotion_clinched"] is None
    assert summary["relegation_avoided"] is None


def test_projection_summary_title_race_states() -> None:
    from seasonline.projection_adapters import _projection_summary

    def team(name: str, clinched: bool, eliminated: bool) -> dict:
        return {"team": name, "clinched_top_n": clinched,
                "eliminated_top_n": eliminated,
                "position_locked": clinched, "magic_achievable": True,
                "promotion_clinched": None, "promotion_eliminated": None,
                "relegation_certain": None, "relegation_avoided": None}

    sealed = _projection_summary(
        [team("A", True, False), team("B", False, True)],
        fixtures_remaining=3, zones_defined=False)
    assert sealed["title_race"] == "sealed"
    assert sealed["alive_teams"] == []
    assert sealed["promotion_clinched"] is None
    open_race = _projection_summary(
        [team("A", False, False), team("B", False, False)],
        fixtures_remaining=3, zones_defined=False)
    assert open_race["title_race"] == "open"
    complete = _projection_summary(
        [team("A", False, False), team("B", False, True)],
        fixtures_remaining=0, zones_defined=False)
    assert complete["title_race"] == "leader_only"
