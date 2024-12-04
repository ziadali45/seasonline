"""Live tariff boards over decided cases and decided appeals."""

from seasonline.repository import Repository
from seasonline.tariff_adapters import (
    season_appeal_deviations,
    season_tariff_consistency,
)
from tests.factories import (
    charge_case,
    decide_appeal,
    decide_case,
    league_setup,
    lodge_appeal,
    make_case,
    make_division,
    make_player,
    make_team,
    refused,
)


def _decided(repo: Repository, setup: dict, team: dict, offence: str, fine: int) -> dict:
    player = make_player(repo, f"Player {offence} {fine}")
    case = make_case(repo, player, team, offence=offence)
    charge_case(repo, case)
    decide_case(repo, case, fine_cents=fine)
    return case


def test_tariff_boards_over_stored_cases(repo: Repository) -> None:
    setup = league_setup(repo)
    tariff_season_id = int(setup["season"]["id"])
    premier_team = setup["teams"][0]
    championship = make_division(repo, tariff_season_id, name="Championship", tier=2)
    champ_team = make_team(repo, int(championship["id"]), "Gamma")
    _decided(repo, setup, premier_team, "violent-conduct", 15_000)
    deviant = _decided(repo, setup, champ_team, "violent-conduct", 30_000)
    _decided(repo, setup, premier_team, "other", 1_000)
    board = season_tariff_consistency(repo, tariff_season_id)
    assert (board["decided_cases"], board["unpriced_cases"],
            board["inconsistent_offences"]) == (2, 1, 1)
    line = board["offences"][0]
    assert (line["offence"], line["divisions"], line["mean_fine_cents"],
            line["fine_spread_basis_points"], line["verdict"]) == (
        "violent_conduct", ["Championship", "Premier"], 22_500, 10_000, "inconsistent")
    assert [(row["division"], row["mean_deviation_basis_points"],
             row["verdict"]) for row in board["divisions"]] == [
        ("Championship", 20_000, "harsh"), ("Premier", 10_000, "aligned")]
    assert [(row["offence"], row["division"], row["verdict"])
            for row in board["matrix"]] == [("violent_conduct", "Championship", "above"),
        ("violent_conduct", "Premier", "at")]
    with refused("appeal_deviations_no_appeals"):
        season_appeal_deviations(repo, tariff_season_id)
    appeal = lodge_appeal(repo, deviant)
    decide_appeal(repo, appeal, uphold=False)
    deviations = season_appeal_deviations(repo, tariff_season_id)
    assert (deviations["appeals"], deviations["still_deviant"]) == (1, 1)
    row = deviations["deviations"][0]
    assert (row["outcome"], row["fine_before_cents"],
            row["fine_after_cents"], row["before_basis_points"],
            row["verdict"]) == ("rejected", 30_000, 30_000, 20_000, "still_deviant")


def test_tariff_boards_refuse_empty_season(repo: Repository) -> None:
    setup = league_setup(repo)
    tariff_season_id = int(setup["season"]["id"])
    with refused("tariff_consistency_no_cases"):
        season_tariff_consistency(repo, tariff_season_id)
    with refused("appeal_deviations_no_cases"):
        season_appeal_deviations(repo, tariff_season_id)


def test_tariff_summary_and_collection_exact(repo: Repository) -> None:
    collection_setup = league_setup(repo)
    collection_season_id = int(collection_setup["season"]["id"])
    collection_premier = collection_setup["teams"][0]
    collection_championship = make_division(
        repo, collection_season_id, name="Championship", tier=2)
    collection_champ_team = make_team(repo, int(collection_championship["id"]), "Gamma")
    _decided(repo, collection_setup, collection_premier, "violent-conduct", 15_000)
    collection_deviant = _decided(repo, collection_setup, collection_champ_team,
        "violent-conduct", 30_000)
    _decided(repo, collection_setup, collection_premier, "dissent", 2_500)
    collection_board = season_tariff_consistency(repo, collection_season_id)
    assert [(collection_row["offence"], collection_row["cases"], collection_row["imposed_cents"],
             collection_row["paid_cents"], collection_row["waived_cents"],
             collection_row["outstanding_cents"], collection_row["collected_basis_points"],
             collection_row["verdict"]) for collection_row in
            collection_board["fine_collection"]] == [
        ("violent_conduct", 2, 45_000, 0, 0, 45_000, 0, "arrears"),
        ("dissent", 1, 2_500, 0, 0, 2_500, 0, "arrears")]
    collection_summary = collection_board["summary"]
    assert (collection_summary["cases"], collection_summary["offences"],
            collection_summary["divisions"], collection_summary["inconsistent_offences"],
            collection_summary["harsh_divisions"], collection_summary["lenient_divisions"],
            collection_summary["worst_offence"], collection_summary["worst_spread_basis_points"],
            collection_summary["verdict"]) == (
        3, 2, 2, 1, 1, 0, "violent_conduct", 10_000, "inconsistent")
    collection_appeal = lodge_appeal(repo, collection_deviant)
    decide_appeal(repo, collection_appeal, uphold=True)
    collection_deviations = season_appeal_deviations(repo, collection_season_id)
    assert [(division_row["division"], division_row["appeals"],
             division_row["upheld"], division_row["rejected"], division_row["withdrawn"],
             division_row["upheld_basis_points"], division_row["verdict"]) for division_row in
            collection_deviations["divisions"]] == [
        ("Championship", 1, 1, 0, 0, 10_000, "appeal_prone")]
    collection_row = collection_deviations["deviations"][0]
    assert (collection_row["outcome"], collection_row["fine_before_cents"],
            collection_row["fine_after_cents"], collection_row["after_basis_points"],
            collection_row["verdict"]) == ("upheld", 30_000, 0, 0, "still_deviant")


def test_tariff_board_severity_exact(repo: Repository) -> None:
    severity_setup = league_setup(repo)
    severity_season_id = int(severity_setup["season"]["id"])
    severity_premier = severity_setup["teams"][0]
    severity_championship = make_division(
        repo, severity_season_id, name="Championship", tier=2)
    severity_champ_team = make_team(
        repo, int(severity_championship["id"]), "Gamma")
    _decided(repo, severity_setup, severity_premier,
             "violent-conduct", 15_000)
    _decided(repo, severity_setup, severity_champ_team,
             "violent-conduct", 30_000)
    _decided(repo, severity_setup, severity_premier, "dissent", 2_500)
    severity_board = season_tariff_consistency(repo, severity_season_id)
    assert [(severity_row["division"], severity_row["cases"],
             severity_row["fines_cents"], severity_row["ban_matches"],
             severity_row["points_deducted"],
             severity_row["mean_deviation_basis_points"],
             severity_row["index"], severity_row["verdict"])
            for severity_row in severity_board["severity"]] == [
        ("Premier", 2, 17_500, 4, 0, 10_000, 60, "standard"),
        ("Championship", 1, 30_000, 3, 0, 20_000, 50, "heavy")]
