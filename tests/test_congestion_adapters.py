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
        divisions[name] = make_division(repo, int(season["id"]), name=name, tier=tier)
        sides[name] = [make_team(repo, int(divisions[name]["id"]), f"{club} {name}", club_name=club)
                       for club in ("Alpha", "Beta")]
    setup = {"season": season, "division": divisions["Premier"],
             "venue": venue, "teams": sides["Premier"]}
    plan = [("Premier", "2026-09-07"), ("Cup", "2026-09-09"),
            ("Premier", "2026-09-12"), ("Playoffs", "2026-09-13"), ("Premier", "2026-09-19")]
    fixtures = []
    for index, (name, on) in enumerate(plan, start=1):
        fixtures.append(make_fixture(repo, setup, division_id=int(divisions[name]["id"]),
            home_team_id=int(sides[name][0]["id"]), away_team_id=int(sides[name][1]["id"]),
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
    assert (alpha_week["club"], alpha_week["week_start"], alpha_week["league"], alpha_week["cup"],
            alpha_week["playoff"], alpha_week["verdict"]) == (
        "Alpha", "2026-09-07", 2, 1, 1, "overloaded")
    assert [(row["fixtures"], row["competitions"], row["verdict"])
            for row in board["venues"]] == [
        (5, ["Cup", "Playoffs", "Premier"], "shared")]
    assert board["venues"][0]["venue"].startswith("Arena")
    assert [(row["club"], row["longest_loaded_weeks"], row["verdict"])
            for row in board["streaks"]] == [("Alpha", 1, "clear"), ("Beta", 1, "clear")]
    risk = season_congestion_risk(repo, congestion_season_id, as_of="2026-09-01")
    assert risk["clubs_at_risk"] == 2
    assert [(row["club"], row["score"], row["verdict"])
            for row in risk["clubs"]] == [("Alpha", 12, "postpone"), ("Beta", 12, "postpone")]
    assert [(row["club"], row["cup_basis_points"], row["verdict"])
            for row in risk["mix"]] == [
        ("Alpha", 2_000, "cup_heavy"), ("Beta", 2_000, "cup_heavy")]
    assert (risk["summary"]["verdict"], risk["summary"]["clubs_at_risk"],
            risk["summary"]["worst_score"]) == ("congested", 2, 12)
    assert [(row["club"], row["one_day"], row["verdict"])
            for row in risk["rest_gaps"]] == [("Alpha", 1, "tight"), ("Beta", 1, "tight")]
    with refused("weekly_load_no_fixtures"):
        season_weekly_load(repo, congestion_season_id, as_of="2027-06-01")
    with refused("congestion_risk_no_fixtures"):
        season_congestion_risk(repo, congestion_season_id, as_of="2027-06-01")


def test_official_double_duty_board(repo: Repository) -> None:
    setup = _combined_setup(repo)
    congestion_season_id = int(setup["season"]["id"])
    official = make_official(repo, "Rita Referee")
    respond_assignment(repo, assign_official(repo, setup["fixtures"][2], official))
    respond_assignment(repo, assign_official(repo, setup["fixtures"][3], official,
        assignment_role="assistant-1"))
    board = season_official_double_duty(repo, congestion_season_id, as_of="2026-09-01")
    assert board["officials_overloaded"] == 0
    row = board["officials"][0]
    assert (row["official"], row["duties"], row["competitions"],
            row["rest_breaches"], row["verdict"]) == (
        "Rita Referee", 2, ["Playoffs", "Premier"], 1, "stretched")
    with refused("double_duty_no_appointments"):
        season_official_double_duty(repo, congestion_season_id, as_of="2027-06-01")


def test_risk_board_pairs_and_candidates_exact(repo: Repository) -> None:
    pair_setup = _combined_setup(repo)
    pair_season_id = int(pair_setup["season"]["id"])
    pair_risk = season_congestion_risk(repo, pair_season_id, as_of="2026-09-01")
    assert [(pair_row["from_competition"], pair_row["to_competition"],
             pair_row["gaps"], pair_row["minimum_gap_days"],
             pair_row["mean_gap_basis_points"], pair_row["breaches"],
             pair_row["verdict"]) for pair_row in
            pair_risk["competition_pairs"]] == [
        ("Premier", "Playoffs", 2, 1, 1_428, 2, "squeezed"),
        ("Premier", "Cup", 2, 2, 2_857, 2, "squeezed"), ("Cup", "Premier", 2, 3, 4_285, 0, "tight"),
        ("Playoffs", "Premier", 2, 6, 8_571, 0, "clear")]
    assert [(candidate_row["club"], candidate_row["competition"],
             candidate_row["on"], candidate_row["relief"], candidate_row["breaches_removed"],
             candidate_row["week_total"]) for candidate_row in
            pair_risk["postponement_candidates"]] == [("Alpha", "Premier", "2026-09-07", 6, 1, 4),
        ("Beta", "Premier", "2026-09-07", 6, 1, 4), ("Alpha", "Cup", "2026-09-09", 6, 1, 4),
        ("Beta", "Cup", "2026-09-09", 6, 1, 4), ("Alpha", "Premier", "2026-09-12", 6, 1, 4)]
    pair_board = season_weekly_load(repo, pair_season_id, as_of="2026-09-01")
    assert [(club_row["club"], club_row["weeks"], club_row["league"],
             club_row["cup"], club_row["playoff"],
             club_row["busiest_week"], club_row["busiest_total"], club_row["overloaded_weeks"],
             club_row["multi_competition_weeks"],
             club_row["verdict"]) for club_row in pair_board["clubs"]] == [
        ("Alpha", 2, 3, 1, 1, "2026-09-07", 4, 1, 1, "overloaded"),
        ("Beta", 2, 3, 1, 1, "2026-09-07", 4, 1, 1, "overloaded")]
    assert [(week_row["club"], week_row["week_start"], week_row["total"],
             week_row["competitions"], week_row["verdict"])
            for week_row in pair_board["weeks"]] == [
        ("Alpha", "2026-09-07", 4, ["Cup", "Playoffs", "Premier"], "overloaded"),
        ("Beta", "2026-09-07", 4, ["Cup", "Playoffs", "Premier"], "overloaded"),
        ("Alpha", "2026-09-14", 1, ["Premier"], "clear"),
        ("Beta", "2026-09-14", 1, ["Premier"], "clear")]


def test_double_duty_roles_and_weeks_exact(repo: Repository) -> None:
    role_setup = _combined_setup(repo)
    role_season_id = int(role_setup["season"]["id"])
    role_official = make_official(repo, "Rita Referee")
    respond_assignment(repo, assign_official(repo, role_setup["fixtures"][2], role_official))
    respond_assignment(repo, assign_official(repo, role_setup["fixtures"][3], role_official,
        assignment_role="assistant-1"))
    role_board = season_official_double_duty(repo, role_season_id, as_of="2026-09-01")
    assert [(role_row["role"], role_row["duties"], role_row["officials"],
             role_row["competitions"], role_row["same_day"],
             role_row["share_basis_points"], role_row["verdict"])
            for role_row in role_board["roles"]] == [
        ("assistant-1", 1, 1, ["Playoffs"], 0, 5_000, "narrow"),
        ("referee", 1, 1, ["Premier"], 0, 5_000, "narrow")]
    assert [(dutyweek_row["official"], dutyweek_row["week_start"],
             dutyweek_row["duties"], dutyweek_row["competitions"],
             dutyweek_row["same_day"], dutyweek_row["verdict"])
            for dutyweek_row in role_board["weeks"]] == [
        ("Rita Referee", "2026-09-07", 2, ["Playoffs", "Premier"], 0, "busy")]
    assert (role_board["summary"]["officials"], role_board["summary"]["duties"],
            role_board["summary"]["overloaded"], role_board["summary"]["stretched"],
            role_board["summary"]["worst_official"], role_board["summary"]["verdict"]) == (
        1, 2, 0, 1, "Rita Referee", "stretched")


def test_weekly_board_spans_exact(repo: Repository) -> None:
    span_setup = _combined_setup(repo)
    span_season_id = int(span_setup["season"]["id"])
    span_board = season_weekly_load(
        repo, span_season_id, as_of="2026-09-01")
    assert [(span_row["club"], span_row["first_on"],
             span_row["last_on"], span_row["days"],
             span_row["fixtures"], span_row["competitions"],
             span_row["density_basis_points"],
             span_row["longest_gap_days"], span_row["verdict"])
            for span_row in span_board["spans"]] == [
        ("Alpha", "2026-09-07", "2026-09-19", 13, 5,
         ["Cup", "Playoffs", "Premier"], 8_974, 6, "compressed"),
        ("Beta", "2026-09-07", "2026-09-19", 13, 5,
         ["Cup", "Playoffs", "Premier"], 8_974, 6, "compressed")]


def test_double_duty_rest_profile_exact(repo: Repository) -> None:
    rest_setup = _combined_setup(repo)
    rest_season_id = int(rest_setup["season"]["id"])
    rest_official = make_official(repo, "Rita Referee")
    respond_assignment(repo, assign_official(
        repo, rest_setup["fixtures"][2], rest_official))
    respond_assignment(repo, assign_official(
        repo, rest_setup["fixtures"][3], rest_official,
        assignment_role="assistant-1"))
    rest_board = season_official_double_duty(
        repo, rest_season_id, as_of="2026-09-01")
    assert [(rest_row["official"], rest_row["duties"],
             rest_row["minimum_gap_days"],
             rest_row["mean_gap_basis_points"], rest_row["breaches"],
             rest_row["cross_competition_breaches"], rest_row["verdict"])
            for rest_row in rest_board["rest"]] == [
        ("Rita Referee", 2, 1, 1_428, 1, 1, "squeezed")]


def test_weekly_board_months_and_weekdays_exact(repo: Repository) -> None:
    monthload_setup = _combined_setup(repo)
    monthload_season_id = int(monthload_setup["season"]["id"])
    monthload_board = season_weekly_load(
        repo, monthload_season_id, as_of="2026-09-01")
    assert [(monthload_row["month_start"], monthload_row["fixtures"],
             monthload_row["clubs"], monthload_row["competitions"],
             monthload_row["share_basis_points"],
             monthload_row["busiest_club_fixtures"],
             monthload_row["verdict"])
            for monthload_row in monthload_board["months"]] == [
        ("2026-09-01", 10, 2, ["Cup", "Playoffs", "Premier"],
         10_000, 5, "peak")]
    assert [(weekday_row["weekday"], weekday_row["fixtures"],
             weekday_row["clubs"], weekday_row["competitions"],
             weekday_row["share_basis_points"], weekday_row["verdict"])
            for weekday_row in monthload_board["weekdays"]] == [
        ("Saturday", 4, 2, ["Premier"], 4_000, "peak"),
        ("Monday", 2, 2, ["Premier"], 2_000, "standard"),
        ("Wednesday", 2, 2, ["Cup"], 2_000, "standard"),
        ("Sunday", 2, 2, ["Playoffs"], 2_000, "standard")]
