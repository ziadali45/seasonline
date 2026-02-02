"""Loan limits, emergency loan and recall engine tests."""

import random
from datetime import date

from seasonline.errors import InputError
from seasonline.loan_rules import (
    LoanEntry,
    emergency_loan_verdict,
    loan_limit_board,
    recall_activation,
)
from tests.factories import refusal_batch


def test_loan_limit_board_exact_caps() -> None:
    board = loan_limit_board((
        LoanEntry("Borrowed One", "in", "Beta", loan_same_division=True),
        LoanEntry("Borrowed Two", "in", "Gamma", loan_same_division=True),
        LoanEntry("Borrowed Three", "in", "Delta", loan_same_division=True),
        LoanEntry("Lent One", "out", "Epsilon"),
        LoanEntry("Lent Two", "out", "Zeta", loan_same_division=True),
    ), club="Alpha", max_in=2, max_out=8, max_same_division_in=2)
    assert (board.loan_in_count, board.loan_out_count, board.loan_same_division_in) == (3, 2, 3)
    assert board.loan_blockers == ("loans_in_over_cap:3/2", "same_division_over_cap:3/2")
    assert board.loan_verdict == "blocked"
    test_clear = loan_limit_board([], club="Alpha")
    assert test_clear.loan_verdict == "within_limits"


JANUARY = [(date(2027, 1, 1), date(2027, 1, 31))]


def _emergency(registered: int, unavailable: int, *, open_now: bool = False):
    return emergency_loan_verdict(registered_goalkeepers=registered,
                                  unavailable_goalkeepers=unavailable, window_open=open_now)


def test_emergency_and_recall_exact() -> None:
    test_crisis = _emergency(3, 2)
    assert test_crisis.emergency_eligible is True
    assert test_crisis.emergency_fit_goalkeepers == 1
    test_open_window = _emergency(3, 3, open_now=True)
    assert test_open_window.emergency_blockers == ("window_open_sign_normally",)
    test_covered = _emergency(3, 1)
    assert test_covered.emergency_blockers == ("fit_goalkeepers:2/2",)
    windows = JANUARY
    active = recall_activation(windows, as_of=date(2027, 1, 20), appearances=6, min_appearances=5)
    assert (active.recall_status, active.recall_days_left) == ("active", 11)
    short = recall_activation(windows, as_of=date(2027, 1, 20), appearances=3, min_appearances=5)
    assert short.recall_status == "appearances_short"
    test_outside = recall_activation(windows, as_of=date(2027, 2, 1), appearances=9)
    assert test_outside.recall_status == "outside_window"


def test_loan_refusals() -> None:
    entry = LoanEntry("Kid", "in", "Beta")
    with refusal_batch("loan_refusals_test_loan_cases") as case:
        case("loan_club_name", lambda: loan_limit_board([entry], club=" "))
        case("loan_max_in", lambda: loan_limit_board([entry], club="Alpha", max_in=21))
        case("loan_max_out", lambda: loan_limit_board([entry], club="Alpha", max_out=31))
        case("loan_max_same_division", lambda: loan_limit_board(
            [entry], club="Alpha", max_in=1, max_same_division_in=2))
        case("loan_entry_names", lambda: loan_limit_board(
            [entry._replace(loan_player="")], club="Alpha"))
        case("loan_direction", lambda: loan_limit_board(
            [entry._replace(loan_direction="sideways")], club="Alpha"))
        case("loan_counterpart_self", lambda: loan_limit_board(
            [entry._replace(loan_counterpart="Alpha")], club="Alpha"))
        case('loan_player_duplicate', lambda: loan_limit_board([entry, entry], club='Alpha'))
        case('loan_goalkeepers', lambda: _emergency(11, 0))
        case("loan_goalkeepers_unavailable", lambda: _emergency(2, 3))
        case("recall_windows_empty", lambda: recall_activation(
            [], as_of=date(2027, 1, 1), appearances=0))
        case("recall_window_span", lambda: recall_activation(
            [(date(2027, 2, 1), date(2027, 1, 1))], as_of=date(2027, 1, 1), appearances=0))
        case("recall_appearances", lambda: recall_activation(
            JANUARY, as_of=date(2027, 1, 1), appearances=-1))
        case("recall_min_appearances", lambda: recall_activation(
            JANUARY, as_of=date(2027, 1, 1), appearances=0, min_appearances=61))


def test_loan_property_counts() -> None:
    rng = random.Random(121001)
    for loan_trial in range(100):
        entries = [LoanEntry(f"P{loan_trial}-{index}", rng.choice(("in", "out")), f"Club{index}",
                             loan_same_division=rng.random() > 0.5)
                   for index in range(rng.randint(0, 11))]
        test_judged = loan_limit_board(entries, club="Alpha")
        assert test_judged.loan_in_count + test_judged.loan_out_count == len(entries)
        assert test_judged.loan_same_division_in <= test_judged.loan_in_count


def test_team_loan_board_over_loan_transfers(repo, setup) -> None:
    from seasonline.loan_adapters import team_loan_board
    from tests.factories import ACTOR, AT, make_player

    test_alpha, test_beta = setup["teams"]
    for test_name in ("Borrowed One", "Borrowed Two"):
        test_loan_player = make_player(repo, test_name, date_of_birth="2005-05-05")
        repo.create("transfer", {
            "player_id": test_loan_player["id"], "from_team_id": test_beta["id"],
            "to_team_id": test_alpha["id"], "season_id": int(setup["season"]["id"]),
            "requested_on": "2026-08-20", "reason": "loan"}, actor=ACTOR, at=AT, status="completed")
    board = team_loan_board(repo, int(test_alpha["id"]), season_id=int(setup["season"]["id"]),
                            as_of="2026-09-15", max_same_division_in=1)
    assert (board["loans_in"], board["same_division_in"]) == (2, 2)
    assert board["blockers"] == ["same_division_over_cap:2/1"]
    assert board["verdict"] == "blocked"


def test_team_loan_board_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    test_payload = cli_json(capsys, demo_db, "team", "loan-board", "--team-id", "1",
                       "--season-id", "1", "--as-of", "2026-09-15")
    assert test_payload["verdict"] == "within_limits"
    assert test_payload["loans"] == []


def _keeper(repo, setup, name: str, *, suspended: bool = False) -> dict:
    from tests.factories import make_player, make_suspension, register_for

    keeper_keeper = make_player(repo, name, position="goalkeeper")
    register_for(repo, keeper_keeper, setup["teams"][0])
    if suspended:
        make_suspension(repo, keeper_keeper)
    return keeper_keeper


def test_emergency_loan_crisis_outside_window(repo, setup) -> None:
    from seasonline.loan_adapters import team_emergency_loan

    _keeper(repo, setup, "Fit Keeper")
    _keeper(repo, setup, "Banned Keeper", suspended=True)
    test_board = team_emergency_loan(repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), as_of="2026-10-15")
    assert test_board["eligible"] is True
    assert test_board["blockers"] == []
    assert (test_board["registered_goalkeepers"], test_board["unavailable_goalkeepers"],
            test_board["fit_goalkeepers"]) == (2, 1, 1)
    assert test_board["window_open"] is False
    test_reasons = {test_row["player"]: test_row["unavailable_reason"]
               for test_row in test_board["goalkeepers"]}
    assert test_reasons == {"Fit Keeper": None, "Banned Keeper": "suspended"}


def test_emergency_loan_open_window_and_cover_block(repo, setup) -> None:
    from seasonline.errors import RefusalError
    from seasonline.loan_adapters import team_emergency_loan
    from tests.factories import refused

    _keeper(repo, setup, "First Keeper")
    _keeper(repo, setup, "Second Keeper")
    alpha = int(setup["teams"][0]["id"])
    loan_rules_season_id = int(setup["season"]["id"])
    covered = team_emergency_loan(repo, alpha, season_id=loan_rules_season_id, as_of="2026-10-15")
    assert covered["eligible"] is False
    assert covered["blockers"] == ["fit_goalkeepers:2/2"]
    inside = team_emergency_loan(repo, alpha, season_id=loan_rules_season_id, as_of="2026-09-15")
    assert inside["open_window"] == "Registration"
    assert inside["blockers"] == ["window_open_sign_normally", "fit_goalkeepers:2/2"]
    from tests.factories import make_league, make_season

    test_other = make_season(repo, int(make_league(repo)["id"]), name="2027-28")
    with refused("emergency_team_season", RefusalError):
        team_emergency_loan(repo, alpha, season_id=int(test_other["id"]), as_of="2026-10-15")


def test_emergency_loan_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    test_payload = cli_json(capsys, demo_db, "team", "emergency-loan",
                       "--team-id", "1", "--season-id", "1", "--as-of", "2026-10-15")
    assert test_payload["team_id"] == 1
    assert test_payload["fit_goalkeepers"] >= 0
    assert isinstance(test_payload["eligible"], bool)


def _loan_transfer(repo, setup, *, reason: str = "loan",
                   status: str = "completed") -> tuple[dict, dict]:
    from tests.factories import ACTOR, AT, make_player

    loan_alpha, loan_beta = setup["teams"]
    player = make_player(repo, "Loanee One")
    transfer = repo.create("transfer", {"player_id": player["id"], "from_team_id": loan_beta["id"],
        "to_team_id": loan_alpha["id"], "season_id": int(setup["season"]["id"]),
        "requested_on": "2026-08-20", "reason": reason}, actor=ACTOR, at=AT, status=status)
    return player, transfer


def test_recall_check_active_in_declared_window(repo, setup) -> None:
    from seasonline.loan_adapters import transfer_recall_check
    from tests.factories import ACTOR, AT, make_fixture

    test_player, test_transfer = _loan_transfer(repo, setup)
    test_fixture = make_fixture(repo, setup)
    test_alpha = setup["teams"][0]
    for test_minute in (10, 70):
        repo.create("match-event", {
            "fixture_id": test_fixture["id"], "team_id": test_alpha["id"],
            "player_id": test_player["id"], "event_type": "goal",
            "minute": test_minute}, actor=ACTOR, at=AT, status="recorded")
    test_board = transfer_recall_check(repo, int(test_transfer["id"]), as_of="2027-01-20",
        min_appearances=1, recall_opens_on="2027-01-01", recall_closes_on="2027-01-31")
    assert test_board["status"] == "active"
    assert test_board["active"] is True
    assert test_board["appearances"] == 1  # two events, one fixture
    assert test_board["days_left"] == 11
    assert test_board["window_basis"] == "declared_clause"
    test_short = transfer_recall_check(repo, int(test_transfer["id"]), as_of="2027-01-20",
        min_appearances=5, recall_opens_on="2027-01-01", recall_closes_on="2027-01-31")
    assert test_short["status"] == "appearances_short"
    test_outside = transfer_recall_check(repo, int(test_transfer["id"]), as_of="2026-10-15")
    assert test_outside["status"] == "outside_window"
    assert test_outside["window_basis"] == "season_windows"


def test_recall_check_refusals(repo, setup) -> None:
    from seasonline.errors import RefusalError
    from seasonline.loan_adapters import transfer_recall_check
    from tests.factories import refused

    _player, test_permanent = _loan_transfer(repo, setup, reason="permanent")
    with refused("recall_not_loan", RefusalError):
        transfer_recall_check(repo, int(test_permanent["id"]), as_of="2027-01-20")
    _player2, test_dead = _loan_transfer(repo, setup, status="cancelled")
    with refused("recall_loan_inactive", RefusalError):
        transfer_recall_check(repo, int(test_dead["id"]), as_of="2027-01-20")
    _player3, test_live = _loan_transfer(repo, setup)
    with refused("recall_window_pair", InputError):
        transfer_recall_check(repo, int(test_live["id"]), as_of="2027-01-20",
                              recall_opens_on="2027-01-01")


def test_recall_check_cli_refuses_unknown_transfer(capsys, demo_db: str) -> None:
    from tests.factories import cli_run

    assert cli_run(demo_db, "transfer", "recall-check",
                   "--transfer-id", "999", "--as-of", "2027-01-20") == 1
    capsys.readouterr()


def test_season_goalkeeper_cover_board(repo, setup) -> None:
    from seasonline.loan_adapters import season_goalkeeper_cover

    _keeper(repo, setup, "Fit Keeper")
    _keeper(repo, setup, "Banned Keeper", suspended=True)
    test_board = season_goalkeeper_cover(
        repo, int(setup["season"]["id"]), as_of="2026-10-15")
    assert test_board["teams"] == 2
    assert test_board["eligible_teams"] == ["Beta", "Alpha"]
    assert test_board["crisis_teams"] == ["Beta", "Alpha"]
    test_alpha = next(test_line for test_line in test_board["cover"]
                 if test_line["team"] == "Alpha")
    assert test_alpha["fit_goalkeepers"] == 1
    assert test_alpha["eligible"] is True
    test_beta = next(test_line for test_line in test_board["cover"] if test_line["team"] == "Beta")
    assert test_beta["registered_goalkeepers"] == 0
    assert test_beta["goalkeepers"] == []


def test_goalkeeper_cover_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    test_payload = cli_json(capsys, demo_db, "season", "goalkeeper-cover",
                       "--season-id", "1", "--as-of", "2026-10-15")
    assert test_payload["teams"] >= 1
    assert len(test_payload["cover"]) == test_payload["teams"]


def test_season_recall_queue_orders_active_first(repo, setup) -> None:
    from seasonline.loan_adapters import season_recall_queue

    _loan_transfer(repo, setup)
    _loan_transfer(repo, setup, status="cancelled")
    test_board = season_recall_queue(repo, int(setup["season"]["id"]), as_of="2027-01-20")
    assert test_board["loans"] == 1  # cancelled loan leaves the queue
    assert test_board["window_basis"] == "season_windows"
    assert test_board["queue"][0]["status"] == "active"  # winter window
    assert test_board["active_recalls"] == ["Loanee One"]
    test_outside = season_recall_queue(repo, int(setup["season"]["id"]), as_of="2026-10-15")
    assert test_outside["queue"][0]["status"] == "outside_window"
    assert test_outside["active_recalls"] == []


def test_recall_queue_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    test_payload = cli_json(capsys, demo_db, "season", "recall-queue",
                       "--season-id", "1", "--as-of", "2027-01-20")
    assert test_payload["loans"] == len(test_payload["queue"])


def test_team_loan_cover_combines_legs(repo, setup) -> None:
    from seasonline.loan_adapters import team_loan_cover

    _keeper(repo, setup, "Fit Keeper")
    _keeper(repo, setup, "Banned Keeper", suspended=True)
    _loan_transfer(repo, setup)
    test_alpha = int(setup["teams"][0]["id"])
    loan_rules_season_id = int(setup["season"]["id"])
    usable = team_loan_cover(repo, test_alpha, season_id=loan_rules_season_id, as_of="2026-10-15")
    assert usable["emergency_eligible"] is True
    assert usable["loan_verdict"] == "within_limits"
    assert usable["usable_now"] is True
    assert usable["blockers"] == []
    capped = team_loan_cover(repo, test_alpha, as_of="2026-10-15", max_in=0,
                             season_id=loan_rules_season_id,
                             max_same_division_in=0)
    assert capped["usable_now"] is False
    assert capped["blockers"] == ["caps:loans_in_over_cap:1/0", "caps:same_division_over_cap:1/0"]


def test_emergency_candidates_names_surplus_clubs(repo, setup) -> None:
    from seasonline.loan_adapters import team_emergency_candidates
    from tests.factories import make_player, register_for

    _keeper(repo, setup, "Fit Keeper")
    test_beta = setup["teams"][1]
    for test_name in ("Beta One", "Beta Two", "Beta Three"):
        test_keeper = make_player(repo, test_name, position="goalkeeper")
        register_for(repo, test_keeper, test_beta)
    test_board = team_emergency_candidates(repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), as_of="2026-10-15")
    assert test_board["emergency_eligible"] is True
    assert test_board["candidate_clubs"] == 1
    test_candidate = test_board["candidates"][0]
    assert test_candidate["team"] == "Beta"
    assert test_candidate["surplus"] == 1
    assert test_candidate["cover_after_lending"] == 2
    assert [test_row["player"] for test_row in test_candidate["candidates"]] == [
        "Beta One", "Beta Three", "Beta Two"]
    test_strict = team_emergency_candidates(repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), as_of="2026-10-15", min_surplus=2)
    assert test_strict["candidate_clubs"] == 0


def test_recall_impact_on_borrowing_squad(repo, setup) -> None:
    from seasonline.loan_adapters import transfer_recall_impact
    from tests.factories import make_player, register_for

    test_player, test_transfer = _loan_transfer(repo, setup)
    test_alpha = setup["teams"][0]
    register_for(repo, test_player, test_alpha)
    test_other = make_player(repo, "Squad Mate", position="midfielder")
    register_for(repo, test_other, test_alpha)
    test_board = transfer_recall_impact(repo, int(test_transfer["id"]), as_of="2027-01-20")
    assert test_board["status"] == "active"
    assert test_board["squad_size"] == 2
    assert test_board["squad_after_recall"] == 1
    assert test_board["roster_minimum"] == 2
    assert test_board["below_roster_minimum"] is True
    assert test_board["loanee_position"] == "unknown"
    assert test_board["position_group"] == 1
    assert test_board["position_group_after"] == 0


def test_emergency_loan_alias_positions_and_inactive_keeper(repo, setup) -> None:
    from seasonline.loan_adapters import team_emergency_loan
    from tests.factories import make_player, register_for

    test_alias_alpha = setup["teams"][0]
    test_alias_gk = make_player(repo, "Alias Gloves", position="GK")
    register_for(repo, test_alias_gk, test_alias_alpha)
    test_retired_keeper = make_player(repo, "Retired Gloves", position="keeper")
    register_for(repo, test_retired_keeper, test_alias_alpha)
    repo.transition("player", int(test_retired_keeper["id"]), "retired",
                    actor="secretary", at="2026-10-01T09:00:00Z")
    test_alias_board = team_emergency_loan(
        repo, int(test_alias_alpha["id"]), season_id=int(setup["season"]["id"]), as_of="2026-11-04")
    assert test_alias_board["registered_goalkeepers"] == 2
    assert test_alias_board["unavailable_goalkeepers"] == 1
    assert test_alias_board["fit_goalkeepers"] == 1
    assert test_alias_board["eligible"] is True
    test_alias_reasons = {test_reason_row["player"]: test_reason_row["unavailable_reason"]
                     for test_reason_row in test_alias_board["goalkeepers"]}
    assert test_alias_reasons == {"Alias Gloves": None, "Retired Gloves": "player_retired"}
    test_alias_positions = {test_position_row["player"]: test_position_row["position"]
                       for test_position_row in test_alias_board["goalkeepers"]}
    assert test_alias_positions == {"Alias Gloves": "GK", "Retired Gloves": "keeper"}


def test_emergency_loan_no_keepers_and_window_boundary(repo, setup) -> None:
    from seasonline.loan_adapters import team_emergency_loan

    test_beta_side = setup["teams"][1]
    test_bare_board = team_emergency_loan(
        repo, int(test_beta_side["id"]), season_id=int(setup["season"]["id"]), as_of="2026-11-04")
    assert test_bare_board["team"] == "Beta"
    assert test_bare_board["goalkeepers"] == []
    assert test_bare_board["registered_goalkeepers"] == 0
    assert test_bare_board["fit_goalkeepers"] == 0
    assert test_bare_board["eligible"] is True
    assert test_bare_board["blockers"] == []
    test_closing_day = team_emergency_loan(
        repo, int(test_beta_side["id"]), season_id=int(setup["season"]["id"]), as_of="2026-09-30")
    assert test_closing_day["window_open"] is True
    assert test_closing_day["open_window"] == "Registration"
    assert test_closing_day["blockers"] == ["window_open_sign_normally"]
    test_winter_day = team_emergency_loan(
        repo, int(test_beta_side["id"]), season_id=int(setup["season"]["id"]), as_of="2027-01-31")
    assert test_winter_day["window_open"] is True
    assert test_winter_day["open_window"] == "Winter"
    test_february_day = team_emergency_loan(
        repo, int(test_beta_side["id"]), season_id=int(setup["season"]["id"]), as_of="2027-02-01")
    assert test_february_day["window_open"] is False
    assert test_february_day["open_window"] is None
    assert test_february_day["eligible"] is True


def test_recall_impact_goalkeeper_cover_after(repo, setup) -> None:
    from seasonline.loan_adapters import transfer_recall_impact
    from tests.factories import make_player, register_for

    test_impact_alpha = setup["teams"][0]
    loaned_keeper, test_keeper_transfer = _loan_transfer(repo, setup)
    repo.update("player", int(loaned_keeper["id"]), {"position": "goalkeeper"}, actor="secretary",
                at="2026-08-21T09:00:00Z")
    register_for(repo, loaned_keeper, test_impact_alpha)
    test_resident_keeper = make_player(repo, "Resident Gloves", position="goalkeeper")
    register_for(repo, test_resident_keeper, test_impact_alpha)
    test_third_keeper = make_player(repo, "Third Gloves", position="gk")
    register_for(repo, test_third_keeper, test_impact_alpha)
    test_keeper_impact = transfer_recall_impact(
        repo, int(test_keeper_transfer["id"]), as_of="2027-01-20")
    assert test_keeper_impact["loanee_position"] == "goalkeeper"
    assert test_keeper_impact["fit_goalkeepers"] == 3
    assert test_keeper_impact["fit_goalkeepers_after"] == 2
    assert test_keeper_impact["squad_size"] == 3
    assert test_keeper_impact["squad_after_recall"] == 2
    assert test_keeper_impact["below_roster_minimum"] is False
    assert test_keeper_impact["position_group"] == 2
    assert test_keeper_impact["position_group_after"] == 1


def test_recall_queue_appearance_gate_orders_short_last(repo, setup) -> None:
    from seasonline.loan_adapters import season_recall_queue

    _loan_transfer(repo, setup)  # one completed loan
    test_gated_queue = season_recall_queue(
        repo, int(setup["season"]["id"]), as_of="2027-01-20", min_appearances=4)
    assert test_gated_queue["loans"] == 1
    assert test_gated_queue["active_recalls"] == []
    assert test_gated_queue["queue"][0]["status"] == "appearances_short"
    assert test_gated_queue["queue"][0]["appearances"] == 0
    assert test_gated_queue["queue"][0]["min_appearances"] == 4
    test_ungated_queue = season_recall_queue(
        repo, int(setup["season"]["id"]), as_of="2027-01-20", min_appearances=0)
    assert test_ungated_queue["active_recalls"] == ["Loanee One"]
    assert test_ungated_queue["queue"][0]["days_left"] == 11
