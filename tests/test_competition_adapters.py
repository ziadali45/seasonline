"""Live adapter tests: cup/movement engines over stored rows."""

from seasonline.competition_adapters import season_congestion
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    cli_json,
    league_setup,
    make_division,
    make_team,
    refused,
)


def _cup_setup(repo: Repository) -> dict:
    """Alpha/Beta in Premier, same clubs again in a Cup division."""
    from tests.factories import make_fixture, make_league, make_season, make_venue

    league = make_league(repo)
    season = make_season(repo, int(league["id"]))
    premier = make_division(repo, int(season["id"]))
    venue = make_venue(repo)
    premier_teams = [make_team(repo, int(premier["id"]), name, club_name=name)
                     for name in ("Alpha", "Beta")]
    cup = make_division(repo, int(season["id"]), name="Cup", tier=1)
    cup_teams = [make_team(repo, int(cup["id"]), f"{name} Cup",
                           club_name=name) for name in ("Alpha", "Beta")]
    setup = {"season": season, "division": premier, "venue": venue,
             "teams": premier_teams, "cup": cup}
    plan = [(premier, premier_teams, "2026-09-05"),
            (cup, cup_teams, "2026-09-07"),
            (premier, premier_teams, "2026-09-12"),
            (cup, cup_teams, "2026-09-13"),
            (premier, premier_teams, "2026-09-26")]
    for index, (division, teams, on) in enumerate(plan, start=1):
        make_fixture(repo, setup, division_id=int(division["id"]),
                     home_team_id=int(teams[0]["id"]),
                     away_team_id=int(teams[1]["id"]),
                     round_number=index, scheduled_on=on)
    return setup


def test_season_congestion_combines_league_and_cup_calendars(
        repo: Repository) -> None:
    setup = _cup_setup(repo)
    board = season_congestion(repo, int(setup["season"]["id"]),
                              as_of="2026-09-01", window_days=14,
                              max_fixtures=4, min_rest_days=2)
    assert board["league_competition"] == "Premier"
    assert board["clubs_overloaded"] == 0
    alpha = next(club for club in board["clubs"] if club["club"] == "Alpha")
    assert (alpha["fixtures"], alpha["cup_fixtures"]) == (5, 2)
    assert (alpha["busiest_window_count"], alpha["verdict"]) == (4, "at_limit")
    assert alpha["busiest_competitions"] == ["Cup", "Premier"]
    assert (alpha["minimum_gap_days"], alpha["rest_violations"]) == (1, 2)
    assert alpha["displaced_league_fixtures"] == 2
    assert board["rest_violation_count"] == 4
    assert {row["cross_competition"] for row in board["violations"]} == {True}


def test_season_congestion_refuses_empty_calendar(repo: Repository) -> None:
    empty_setup = league_setup(repo)
    with refused("congestion_no_fixtures"):
        season_congestion(repo, int(empty_setup["season"]["id"]), as_of="2026-09-01")


def test_season_congestion_cli_verb(capsys, demo_db: str) -> None:
    payload = cli_json(capsys, demo_db, "season", "congestion",
                       "--season-id", "1", "--as-of", "2026-09-01")
    assert payload["season_id"] == 1
    assert payload["clubs"]


def test_season_cup_entry_gates_by_tier_and_squad(repo: Repository) -> None:
    from seasonline.competition_adapters import season_cup_entry

    entry_setup = _cup_setup(repo)
    board = season_cup_entry(repo, int(entry_setup["season"]["id"]),
                             as_of="2026-09-30", min_registered_players=0)
    assert (board["eligible"], board["refused"]) == (4, 0)
    assert [team["seed_rank"] for team in board["teams"]] == [1, 2, 3, 4]
    strict = season_cup_entry(repo, int(entry_setup["season"]["id"]),
                              as_of="2026-09-30")
    assert (strict["eligible"], strict["refused"]) == (0, 4)
    assert {tuple(team["blockers"]) for team in strict["teams"]} == {
        ("squad_short:0/11",)}
    assert strict["eligible_basis_points"] == 0


def test_season_cup_entry_cli_verb(capsys, demo_db: str) -> None:
    payload = cli_json(capsys, demo_db, "season", "cup-entry",
                       "--season-id", "1", "--as-of", "2026-09-30",
                       "--min-registered-players", "0")
    assert payload["eligible"] >= 1
    assert payload["teams"][0]["seed_rank"] == 1


def test_season_cup_pots_and_preliminary_draw(repo: Repository) -> None:
    from seasonline.competition_adapters import season_cup_pots

    pots_setup = _cup_setup(repo)
    board = season_cup_pots(repo, int(pots_setup["season"]["id"]),
                            as_of="2026-09-30", pot_count=2,
                            min_registered_players=0)
    assert [pot["teams"] for pot in board["pots"]] == [
        board["pots"][0]["teams"], board["pots"][1]["teams"]]
    assert sorted(team for pot in board["pots"] for team in pot["teams"]) == [
        "Alpha", "Alpha Cup", "Beta", "Beta Cup"]
    assert (board["bracket_size"], board["bye_teams"]) == (4, [])
    assert [(tie["home_rank"], tie["away_rank"])
            for tie in board["preliminary_ties"]] == [(1, 4), (2, 3)]


def test_season_cup_pots_cli_verb(capsys, demo_db: str) -> None:
    payload = cli_json(capsys, demo_db, "season", "cup-pots",
                       "--season-id", "1", "--as-of", "2026-09-30",  # pots board
                       "--pot-count", "2", "--min-registered-players", "0")
    assert len(payload["pots"]) == 2
    assert payload["eligible"] == 4


def test_division_movement_plan_with_playoff_slots(repo: Repository) -> None:
    from seasonline.competition_adapters import division_movement
    from tests.factories import played_division

    played_setup = played_division(repo)  # Alpha top, Delta bottom
    board = division_movement(
        repo, int(played_setup["division"]["id"]), as_of="2026-12-31",
        playoff_places=2, promotion_places=1, relegation_places=0)
    assert board["complete"] is True
    assert board["promoted"] == ["Alpha"]
    assert board["promotion_playoff"] == ["Beta", "Gamma"]
    assert board["relegated"] == []
    assert board["staying"] == ["Delta"]
    assert [team["fate"] for team in board["teams"]] == [
        "promoted", "promotion_playoff", "promotion_playoff", "stays"]


def test_division_movement_cli_verb(capsys, demo_db: str) -> None:
    payload = cli_json(capsys, demo_db, "division", "movement",
                       "--division-id", "1", "--as-of", "2026-12-31",
                       "--promotion-places", "1", "--relegation-places", "1")
    assert len(payload["promoted"]) == 1
    assert len(payload["relegated"]) == 1


def test_season_composition_swaps_promoted_and_relegated(repo) -> None:
    from seasonline.competition_adapters import season_composition
    from tests.factories import make_division, make_team, played_division

    top_setup = played_division(repo)
    season_id = int(top_setup["season"]["id"])
    repo.update("division", int(top_setup["division"]["id"]),
                {"promotion_places": 0, "relegation_places": 1},
                actor=ACTOR, at=AT)
    lower = make_division(repo, season_id, name="Championship", tier=2,
                          promotion_places=1, relegation_places=0)
    for name in ("Echo", "Foxtrot", "Golf", "Hotel"):
        make_team(repo, int(lower["id"]), name)
    board = season_composition(repo, season_id, as_of="2026-12-31")
    assert [tier["division"] for tier in board["tiers"]] == [
        "Premier", "Championship"]
    premier, championship = board["tiers"]
    assert premier["departing"] == ["Delta"]
    assert premier["arriving"] == ["Echo"]
    assert premier["next_size"] == 4
    assert championship["arriving"] == ["Delta"]
    assert championship["departing"] == ["Echo"]
    assert board["balanced"] is True


def test_season_composition_cli_verb(capsys, demo_db: str) -> None:
    payload = cli_json(capsys, demo_db, "season", "composition",
                       "--season-id", "1", "--as-of", "2026-12-31")
    assert payload["tiers"]
    assert payload["tiers"][0]["next_size"] >= 1


def test_division_promotion_playoff_board_and_cli(repo, capsys, demo_db) -> None:
    from seasonline.movement_adapters import division_promotion_playoff
    from tests.factories import played_division

    playoff_setup = played_division(repo)
    board = division_promotion_playoff(
        repo, int(playoff_setup["division"]["id"]), as_of="2026-12-31",
        playoff_places=2, promotion_places=1)
    assert [(tie["first_leg_home"], tie["away"]) for tie in board["ties"]] == [
        ("Gamma", "Beta")]
    payload = cli_json(capsys, demo_db, "division", "promotion-playoff",
                       "--division-id", "1", "--as-of", "2026-12-31",  # playoff board
                       "--playoff-places", "2", "--promotion-places", "1")
    assert len(payload["ties"]) == 1


def test_season_cup_groups_snake_draw(repo, capsys, demo_db) -> None:
    from seasonline.competition_adapters import season_cup_groups

    groups_setup = _cup_setup(repo)
    board = season_cup_groups(repo, int(groups_setup["season"]["id"]),
                              as_of="2026-09-30", group_count=2,
                              min_registered_players=0)
    assert [group["rank_sum"] for group in board["groups"]] == [5, 5]
    assert board["rank_sum_spread"] == 0
    assert board["spread_basis_points"] == 0
    assert sorted(team for group in board["groups"]
                  for team in group["teams"]) == [
        "Alpha", "Alpha Cup", "Beta", "Beta Cup"]  # every club once
    payload = cli_json(capsys, demo_db, "season", "cup-groups",
                       "--season-id", "1", "--as-of", "2026-09-30",  # groups board
                       "--group-count", "2", "--min-registered-players", "0")
    assert len(payload["groups"]) == 2


def test_season_cup_calendar_composes_readiness(repo, capsys, demo_db) -> None:
    from seasonline.competition_adapters import season_cup_calendar

    calendar_setup = _cup_setup(repo)
    board = season_cup_calendar(repo, int(calendar_setup["season"]["id"]),
                                as_of="2026-09-01", group_count=2,
                                min_registered_players=0)
    assert board["ready"] is False
    assert board["blockers"] == ["rest_violations:4"]
    assert (board["eligible"], board["refused"]) == (4, 0)  # calendar field
    assert board["bracket_size"] == 4
    assert board["congestion"]["clubs"]
    assert board["groups"]["groups"]
    payload = cli_json(capsys, demo_db, "season", "cup-calendar",
                       "--season-id", "1", "--as-of", "2026-09-01",
                       "--group-count", "2", "--min-registered-players", "0")  # calendar cli
    assert payload["eligible"] == 4  # calendar cli
    assert isinstance(payload["ready"], bool)


def test_division_movement_live_reprieve_for_withdrawn_team(repo) -> None:
    from seasonline.movement_adapters import division_movement
    from tests.factories import played_division

    reprieve_setup = played_division(repo)
    gamma = reprieve_setup["teams"][2]
    repo.transition("team", int(gamma["id"]), "withdrawn",
                    actor=ACTOR, at=AT)
    board = division_movement(  # reprieve board
        repo, int(reprieve_setup["division"]["id"]), as_of="2026-12-31",
        promotion_places=1, relegation_places=1)
    assert board["withdrawn"] == ["Gamma"]
    assert board["reprieved"] == ["Delta"]
    assert board["unfilled_vacancies"] == 0
    fates = {team["team"]: team["fate"] for team in board["teams"]}
    assert fates == {"Alpha": "promoted", "Beta": "stays",
                     "Gamma": "withdrawn", "Delta": "stays"}


def test_season_cup_entry_withdrawn_team_is_refused_by_name(repo) -> None:
    from seasonline.competition_adapters import season_cup_entry
    from tests.factories import league_setup

    withdrawn_setup = league_setup(repo)
    repo.transition("team", int(withdrawn_setup["teams"][1]["id"]),
                    "withdrawn", actor=ACTOR, at=AT)
    board = season_cup_entry(repo, int(withdrawn_setup["season"]["id"]),
                             as_of="2026-09-30", min_registered_players=0)  # withdrawn field
    beta = next(team for team in board["teams"] if team["team"] == "Beta")
    assert (beta["eligible"], beta["blockers"], beta["seed_rank"]) == (
        False, ["withdrawn"], None)
    assert (board["eligible"], board["refused"]) == (1, 1)


def test_season_congestion_overload_verdict_at_tight_limit(repo) -> None:
    overload_setup = _cup_setup(repo)
    board = season_congestion(repo, int(overload_setup["season"]["id"]),
                              as_of="2026-09-01", window_days=14,  # tight limit
                              max_fixtures=3, min_rest_days=2)
    assert board["clubs_overloaded"] == 2
    overloaded_alpha = next(club for club in board["clubs"]
                            if club["club"] == "Alpha")
    assert overloaded_alpha["verdict"] == "overloaded"
    assert overloaded_alpha["congestion_basis_points"] == 13333
    assert overloaded_alpha["windows_over_limit"] >= 1


def test_season_composition_unbalanced_charter_names_itself(repo) -> None:
    from seasonline.movement_adapters import season_composition
    from tests.factories import make_division, make_team, played_division

    charter_setup = played_division(repo)
    season_id = int(charter_setup["season"]["id"])
    repo.update("division", int(charter_setup["division"]["id"]),
                {"promotion_places": 0, "relegation_places": 0},
                actor=ACTOR, at=AT)  # charter places
    charter_lower = make_division(repo, season_id, name="Championship", tier=2,
                          promotion_places=2, relegation_places=0)
    for charter_name in ("Echo", "Foxtrot", "Golf", "Hotel"):
        make_team(repo, int(charter_lower["id"]), charter_name)
    board = season_composition(repo, season_id, as_of="2026-12-31")  # charter
    premier = board["tiers"][0]
    assert premier["next_size"] == 6
    assert premier["balance_verdict"] == "over_capacity"
    assert premier["headroom"] == -2
    assert board["balanced"] is False
