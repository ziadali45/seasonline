"""Live congestion boards over stored league, cup and playoff rows."""

from seasonline.congestion_adapters import (
    season_congestion_risk,
    season_official_double_duty,
    season_weekly_load,
)
from seasonline.repository import Repository
from tests.factories import (
    assign_official,
    make_division,
    make_fixture,
    make_league,
    make_official,
    make_season,
    make_team,
    make_venue,
    refused,
    respond_assignment,
)


def _combined_setup(repo: Repository) -> dict:
    """Alpha/Beta clubs fielding league, cup and playoff sides."""
    league = make_league(repo)
    season = make_season(repo, int(league["id"]))
    venue = make_venue(repo)
    divisions = {}
    sides = {}
    for name, tier in (("Premier", 1), ("Cup", 1), ("Playoffs", 1)):
        divisions[name] = make_division(repo, int(season["id"]), name=name,
                                        tier=tier)
        sides[name] = [make_team(repo, int(divisions[name]["id"]),
                                 f"{club} {name}", club_name=club)
                       for club in ("Alpha", "Beta")]
    setup = {"season": season, "division": divisions["Premier"],
             "venue": venue, "teams": sides["Premier"]}
    plan = [("Premier", "2026-09-07"), ("Cup", "2026-09-09"),
            ("Premier", "2026-09-12"), ("Playoffs", "2026-09-13"),
            ("Premier", "2026-09-19")]
    fixtures = []
    for index, (name, on) in enumerate(plan, start=1):
        fixtures.append(make_fixture(
            repo, setup, division_id=int(divisions[name]["id"]),
            home_team_id=int(sides[name][0]["id"]),
            away_team_id=int(sides[name][1]["id"]),
            round_number=index, scheduled_on=on))
    setup["fixtures"] = fixtures
    return setup


def test_weekly_load_and_risk_boards(repo: Repository) -> None:
    setup = _combined_setup(repo)
    congestion_season_id = int(setup["season"]["id"])
    board = season_weekly_load(repo, congestion_season_id, as_of="2026-09-01")
    assert (board["club_weeks"], board["overloaded_weeks"]) == (4, 2)
    assert board["multi_competition_share_basis_points"] == 5000
    alpha_week = board["weeks"][0]
    assert (alpha_week["club"], alpha_week["week_start"],
            alpha_week["league"], alpha_week["cup"],
            alpha_week["playoff"], alpha_week["verdict"]) == (
        "Alpha", "2026-09-07", 2, 1, 1, "overloaded")
    assert [(row["venue"], row["fixtures"], row["competitions"],
             row["verdict"]) for row in board["venues"]] == [
        ("Arena 2", 5, ["Cup", "Playoffs", "Premier"], "shared")]
    assert [(row["club"], row["longest_loaded_weeks"], row["verdict"])
            for row in board["streaks"]] == [
        ("Alpha", 1, "clear"), ("Beta", 1, "clear")]
    risk = season_congestion_risk(repo, congestion_season_id, as_of="2026-09-01")
    assert risk["clubs_at_risk"] == 2
    assert [(row["club"], row["score"], row["verdict"])
            for row in risk["clubs"]] == [
        ("Alpha", 12, "postpone"), ("Beta", 12, "postpone")]
    assert [(row["club"], row["cup_basis_points"], row["verdict"])
            for row in risk["mix"]] == [
        ("Alpha", 2_000, "cup_heavy"), ("Beta", 2_000, "cup_heavy")]
    assert (risk["summary"]["verdict"], risk["summary"]["clubs_at_risk"],
            risk["summary"]["worst_score"]) == ("congested", 2, 12)
    assert [(row["club"], row["one_day"], row["verdict"])
            for row in risk["rest_gaps"]] == [
        ("Alpha", 1, "tight"), ("Beta", 1, "tight")]
    with refused("weekly_load_no_fixtures"):
        season_weekly_load(repo, congestion_season_id, as_of="2027-06-01")
    with refused("congestion_risk_no_fixtures"):
        season_congestion_risk(repo, congestion_season_id, as_of="2027-06-01")


def test_official_double_duty_board(repo: Repository) -> None:
    setup = _combined_setup(repo)
    congestion_season_id = int(setup["season"]["id"])
    official = make_official(repo, "Rita Referee")
    respond_assignment(repo, assign_official(
        repo, setup["fixtures"][2], official))
    respond_assignment(repo, assign_official(
        repo, setup["fixtures"][3], official,
        assignment_role="assistant-1"))
    board = season_official_double_duty(repo, congestion_season_id, as_of="2026-09-01")
    assert board["officials_overloaded"] == 0
    row = board["officials"][0]
    assert (row["official"], row["duties"], row["competitions"],
            row["rest_breaches"], row["verdict"]) == (
        "Rita Referee", 2, ["Playoffs", "Premier"], 1, "stretched")
    with refused("double_duty_no_appointments"):
        season_official_double_duty(repo, congestion_season_id, as_of="2027-06-01")
