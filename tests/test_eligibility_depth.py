"""Squad depth and registration window risk."""

from seasonline.eligibility_depth import (
    position_group,
    registration_window_risk,
    squad_position_depth,
)
from seasonline.repository import Repository
from tests.factories import refusal_batch


def test_position_group_normalisation() -> None:
    assert position_group("GK") == "goalkeeper"
    assert position_group("Centre-Back") == "defender"
    assert position_group("striker") == "forward"
    assert position_group(None) == "unspecified"
    assert position_group("utility") == "unspecified"


def test_squad_position_depth_names_thin_groups() -> None:
    depth_positions = (["goalkeeper"] + ["defender"] * 5
                       + ["midfielder"] * 4 + ["forward"] * 2 + [None])
    depth_verdict = squad_position_depth(depth_positions)
    assert depth_verdict.depth_total == 13
    assert dict(depth_verdict.depth_counts)["unspecified"] == 1
    assert depth_verdict.depth_thin_groups == ("goalkeeper", "forward")
    assert depth_verdict.depth_blockers == (
        "thin_position_group:goalkeeper:1/2",
        "thin_position_group:forward:2/4")
    depth_custom = squad_position_depth(
        depth_positions, minimums={"goalkeeper": 1})
    assert depth_custom.depth_thin_groups == ()
    with refusal_batch("squad_position_depth_names_thin_groups") as case:
        case('depth_group', lambda: squad_position_depth([], minimums={'coach': 1}))
        case('depth_minimum', lambda: squad_position_depth([], minimums={'forward': 31}))


def test_registration_window_risk_against_season_dates() -> None:
    window_verdict = registration_window_risk(
        ("2026-08-01", "2027-01-15", "2027-06-01", None),
        registration_closes_on="2026-09-01", season_ends_on="2027-05-31")
    assert window_verdict.window_expiring_before_close == 1
    assert window_verdict.window_expiring_before_end == 2
    assert window_verdict.window_share_before_end_bp == 6666
    assert window_verdict.window_blockers == (
        "expiring_before_season_end:2",
        "expiring_before_registration_close:1")
    with refusal_batch("registration_window_risk_against_season_dates") as case:
        case('window_order',
             lambda: registration_window_risk(
                 (),
                 registration_closes_on='2027-06-01',
                 season_ends_on='2027-05-31',
             ))


def test_team_squad_depth_board(repo: Repository) -> None:
    from seasonline.eligibility_depth import team_squad_depth
    from tests.factories import league_setup, make_player, register_for

    depth_setup = league_setup(repo)
    depth_keeper = make_player(repo, "Depth Keeper", position="goalkeeper")
    register_for(repo, depth_keeper, depth_setup["teams"][0])
    depth_board = team_squad_depth(repo, int(depth_setup["teams"][0]["id"]),
        season_id=int(depth_setup["season"]["id"]), as_of="2026-09-01")
    assert depth_board["squad"] == 1
    assert depth_board["counts"]["goalkeeper"] == 1
    assert "goalkeeper" in depth_board["thin_groups"]
    assert depth_board["team"] == "Alpha"


def test_availability_depth_exact_counts() -> None:
    from seasonline.eligibility_depth import availability_depth

    availability_verdict = availability_depth(squad=18, suspended=2, no_clearance=3)
    assert availability_verdict.availability_available == 13
    assert availability_verdict.availability_share_bp == 7222
    assert availability_verdict.availability_blockers == (
        "suspended_players:2", "players_without_clearance:3")
    availability_thin = availability_depth(squad=12, suspended=2,
                                           no_clearance=0)
    assert availability_thin.availability_blockers[0] == (
        "available_below_minimum:10/11")
    with refusal_batch("availability_depth_exact_counts") as case:
        case('availability_order', lambda: availability_depth(squad=5, suspended=4, no_clearance=2))


def test_homegrown_pathway_forecast_projects_next_season() -> None:
    from seasonline.eligibility_depth import homegrown_pathway_forecast

    pathway_verdict = homegrown_pathway_forecast(
        (("Ana", 3, 3), ("Ben", 2, 1), ("Cid", 0, 2), ("Dee", 1, 0),
         ("Eli", 0, 0)),
        required_years=3, quota_minimum=4)
    assert pathway_verdict.pathway_qualifying_next == ("Ben", "Cid")
    assert pathway_verdict.pathway_two_years_short == 1
    assert pathway_verdict.pathway_projected_homegrown == 3
    assert pathway_verdict.pathway_blockers == (
        "projected_homegrown_shortfall:1",)


def test_registration_risk_summary_names_blocked_squads() -> None:
    from seasonline.eligibility_summaries import registration_risk_summary

    risk_summary = registration_risk_summary(
        (("Alpha", ("2026-08-01", "2027-06-01")),
         ("Beta", ("2027-06-01", None))),
        registration_closes_on="2026-09-01", season_ends_on="2027-05-01")
    assert risk_summary["expiring_before_close"] == 1
    assert risk_summary["expiring_before_end"] == 1
    assert risk_summary["blocked_squads"] == ["Alpha"]


def test_availability_and_pathway_summaries() -> None:
    from seasonline.eligibility_summaries import (
        availability_summary,
        pathway_summary,
    )

    availability_row = availability_summary(
        squad=18, suspended=2, no_clearance=1)
    assert availability_row["available"] == 15
    assert availability_row["blockers"] == [
        "suspended_players:2", "players_without_clearance:1"]
    pathway_row = pathway_summary(
        (("Ana", 3, 3), ("Ben", 2, 2)), quota_minimum=2)
    assert pathway_row["qualifying_next_season"] == ["Ben"]
    assert pathway_row["projected_homegrown"] == 2


def test_position_depth_summary_row() -> None:
    from seasonline.eligibility_summaries import position_depth_summary

    depth_row = position_depth_summary(
        ("goalkeeper", "goalkeeper", "defender", None))
    assert depth_row["players"] == 4
    assert depth_row["counts"]["goalkeeper"] == 2
    assert "defender" in depth_row["thin_groups"]


def test_team_depth_and_transition_summaries(repo: Repository) -> None:
    from seasonline.eligibility_summaries import (
        division_transition_summary,
        team_depth_summary,
    )
    from tests.factories import league_setup, make_player, register_for

    depth_league = league_setup(repo)
    depth_player = make_player(repo, "Depth Ana", date_of_birth="2010-09-02")
    register_for(repo, depth_player, depth_league["teams"][0])
    depth_row = team_depth_summary(repo, int(depth_league["teams"][0]["id"]),
        season_id=int(depth_league["season"]["id"]), as_of="2026-09-01")
    assert depth_row["squad"] == 1
    transition_row = division_transition_summary(
        repo, int(depth_league["division"]["id"]), as_of="2026-09-01", next_on="2027-09-01")
    assert transition_row["players"] == 1
