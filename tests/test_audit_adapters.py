"""Live audit adapters over stored rows."""

from __future__ import annotations

from seasonline import audit_adapters
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    make_division,
    make_player,
    make_team,
    register_approved,
)


def test_roster_audit_clean_unbanded_squad( repo: Repository, setup: dict, alpha: dict) -> None:
    keeper = make_player(repo, "Gail Keeper", position="goalkeeper",
                         shirt_number=1)
    striker = make_player(repo, "Sam Striker", position="forward",
                          shirt_number=9)
    register_approved(repo, int(keeper["id"]), int(alpha["id"]))
    register_approved(repo, int(striker["id"]), int(alpha["id"]))
    audit = audit_adapters.team_roster_audit(repo, int(alpha["id"]))
    assert audit["team"] == "Alpha"
    assert audit["age_band"] is None
    assert audit["size"] == 2
    assert audit["goalkeepers"] == 1
    assert audit["ok"] is True
    assert audit["issues"] == []
    assert audit["group_counts"] == [["unbanded", 2]]
    assert [(row["player"], row["shirt_number"], row["age_category"])
            for row in audit["players"]] == [
        ("Gail Keeper", 1, "unbanded"), ("Sam Striker", 9, "unbanded")]
    empty = audit_adapters.team_roster_audit(
        repo, int(setup["teams"][1]["id"]))
    assert empty["ok"] is False
    assert empty["issues"] == ["roster_too_small:0<2",
                               "goalkeepers_short:0<1"]


def test_roster_audit_age_band_catches_drift( repo: Repository, setup: dict) -> None:
    division = make_division(repo, int(setup["season"]["id"]),
                             name="Under 30", min_age=18, max_age=30)
    team = make_team(repo, int(division["id"]), "Gamma")
    squad = [
        make_player(repo, "Gail Keeper", position="goalkeeper",
                    shirt_number=1),
        make_player(repo, "Old Pro", position="forward", shirt_number=9,
                    date_of_birth="1990-01-01"),
        make_player(repo, "Young Prospect", position="midfielder",
                    shirt_number=8, date_of_birth="2010-06-01"),
    ]
    for player in squad:
        # Direct approved rows model imported drift the audit must catch.
        repo.create("registration", {
            "player_id": player["id"], "team_id": team["id"],
            "season_id": setup["season"]["id"],
            "registered_on": "2026-08-15",
        }, actor=ACTOR, at=AT, status="approved")
    audit = audit_adapters.team_roster_audit(repo, int(team["id"]))
    assert audit["age_band"] == {"min_age": 18, "max_age": 30}
    assert audit["ok"] is False
    assert audit["issues"] == [
        f"age_ineligible:{squad[1]['id']}:too_old",
        f"age_ineligible:{squad[2]['id']}:too_young"]
    assert audit["group_counts"] == [["in_band", 1], ["too_old", 1],
                                     ["too_young", 1]]
    ages = {row["player"]: row["age_at_season_start"]
            for row in audit["players"]}
    assert ages == {"Gail Keeper": 22, "Old Pro": 36,
                    "Young Prospect": 16}
    playing_up = audit_adapters.team_roster_audit(
        repo, int(team["id"]), playing_up_years=2)
    assert playing_up["issues"] == [
        f"age_ineligible:{squad[1]['id']}:too_old"]
    assert ["playing_up", 1] in playing_up["group_counts"]


def test_calendar_audit_fairness_and_spacing( repo: Repository, setup: dict, fixture: dict,
        alpha: dict, beta: dict) -> None:
    # Return fixture the same afternoon, direct row: the write path
    # would refuse the pitch clash the audit exists to surface.
    second = repo.create("fixture", {
        "division_id": setup["division"]["id"],
        "home_team_id": beta["id"], "away_team_id": alpha["id"],
        "venue_id": setup["venue"]["id"], "round_number": 2,
        "scheduled_on": "2026-09-05", "kickoff_at": "16:00", "pitch": 1,
    }, actor=ACTOR, at=AT, status="scheduled")
    audit = audit_adapters.division_calendar_audit(
        repo, int(setup["division"]["id"]))
    assert audit["fixture_count"] == 2
    assert audit["round_numbers"] == [1, 2]
    assert audit["issues"] == []
    assert audit["ok"] is False  # spacing breach below
    fairness = audit["fairness"]
    assert fairness["total_breaks"] == 0
    assert fairness["max_streak"] == 1
    assert [(row["team"], row["home_count"], row["away_count"])
            for row in fairness["teams"]] == [
        ("Alpha", 1, 1), ("Beta", 1, 1)]
    assert audit["spacing"] == {
        "min_gap_minutes": 30,
        "violations": [{
            "venue_id": setup["venue"]["id"], "pitch": 1,
            "day": "2026-09-05",
            "first_fixture_id": fixture["id"],
            "second_fixture_id": second["id"],
            "gap_minutes": -60, "required_minutes": 30}]}
    relaxed = audit_adapters.division_calendar_audit(
        repo, int(setup["division"]["id"]), min_gap_minutes=0)
    assert relaxed["spacing"]["violations"][0]["gap_minutes"] == -60


def test_calendar_slices_skip_self_and_overrun() -> None:
    from seasonline.audit_adapters import _calendar_slices

    rows = [
        {"id": 1, "home_team_id": 1, "away_team_id": 1,
         "kickoff_at": "15:00", "round_number": 1, "venue_id": 1,
         "pitch": 1, "scheduled_on": "2026-09-05"},
        {"id": 2, "home_team_id": 1, "away_team_id": 2,
         "kickoff_at": "23:30", "round_number": 1, "venue_id": 1,
         "pitch": 1, "scheduled_on": "2026-09-05"},
        {"id": 3, "home_team_id": 1, "away_team_id": 2,
         "kickoff_at": "15:00", "round_number": 2, "venue_id": None,
         "pitch": 2, "scheduled_on": "2026-09-12"},
    ]
    rounds, candidates, issues, duplicate = _calendar_slices(rows, 120)
    assert issues == ["self_fixture:1", "fixture_overruns_day:2"]
    assert rounds == {1: [(1, 2)], 2: [(1, 2)]}
    assert [item.fixture_id for item in candidates] == [3]
    assert duplicate is False
    empty = _calendar_slices([], 120)
    assert empty[2] == ["no_fixtures"]
