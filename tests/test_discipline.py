
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    card_totals,
    charge_case,
    decide_appeal,
    decide_case,
    dismiss_case,
    league_setup,
    lodge_appeal,
    make_case,
    make_fixture,
    make_player,
    make_registered_player,
    player_banned_on,
    record_result,
    refresh_suspensions,
    refused,
    report_case,
    round_robin,
    standings_on,
    stored_row,
)


def _case(repo: Repository, offence: str = "violent-conduct") -> tuple[dict, dict]:
    case_setup = league_setup(repo)
    case_player = make_player(repo, "Hot Head")
    case_case = make_case(repo, case_player, case_setup["teams"][0], offence=offence)
    return case_setup, case_case | {"player_id": case_player["id"]}


def test_report_needs_subject(repo: Repository) -> None:
    with refused("case_subject", InputError):
        report_case(repo, offence="dissent", reported_on="2026-09-06")


def test_decide_applies_default_ban_and_fine(repo: Repository) -> None:
    _setup, test_case = _case(repo)
    charge_case(repo, test_case)
    test_outcome = decide_case(repo, test_case, fine_cents=5000)
    assert test_outcome["matches_banned"] == 3  # violent-conduct default
    test_suspension = test_outcome["suspension"]
    assert test_suspension is not None and test_suspension["status"] == "active"
    assert test_suspension["starts_on"] == "2026-09-10"
    test_fine = test_outcome["fine"]
    assert test_fine is not None and test_fine["amount_cents"] == 5000
    assert test_fine["status"] == "imposed"
    test_banned = player_banned_on(repo, int(test_case["player_id"]), "2026-09-12")
    assert test_banned is not None and test_banned["matches_banned"] == 3
    assert player_banned_on(repo, int(test_case["player_id"]), "2026-09-01") is None


def test_decide_explicit_ban_and_deduction(repo: Repository) -> None:
    test_setup, test_case = _case(repo, offence="ineligible-player")
    test_outcome = decide_case(repo, test_case, matches_banned=0, points_deducted=3)
    assert test_outcome["suspension"] is None
    test_decided = stored_row(repo, "discipline-case", test_case)
    assert test_decided["points_deducted"] == 3
    assert test_decided["team_id"] == test_setup["teams"][0]["id"]


def test_dismiss_and_closed_case_refusals(repo: Repository) -> None:
    _setup, test_case = _case(repo, offence="dissent")
    test_dismissed = dismiss_case(repo, test_case, "mistaken identity")
    assert test_dismissed["status"] == "dismissed"
    with refused("case_not_decidable"):
        decide_case(repo, test_case)


def _decided_with_sanctions(repo: Repository) -> dict:
    _setup, decided_case = _case(repo)
    decide_case(repo, decided_case, fine_cents=5000, points_deducted=2)
    return decided_case


def test_appeal_upheld_lifts_and_waives(repo: Repository) -> None:
    test_case = _decided_with_sanctions(repo)
    test_appeal = lodge_appeal(repo, test_case, fee_cents=1000)
    with refused("appeal_needs_decision"):
        lodge_appeal(repo, test_case, lodged_on="2026-09-13",
                     grounds="second appeal")
    test_outcome = decide_appeal(repo, test_appeal, uphold=True)
    assert test_outcome["suspensions_lifted"] == 1
    assert test_outcome["fines_waived"] == 1
    test_after_appeal = stored_row(repo, "discipline-case", test_case)
    assert test_after_appeal["points_deducted"] == 0
    assert player_banned_on(repo, int(test_case["player_id"]), "2026-09-12") is None


def test_appeal_rejected_keeps_sanctions(repo: Repository) -> None:
    test_case = _decided_with_sanctions(repo)
    test_appeal = lodge_appeal(repo, test_case, grounds="please reconsider")
    test_outcome = decide_appeal(repo, test_appeal, uphold=False)
    assert test_outcome["suspensions_lifted"] == 0
    assert test_outcome["fines_waived"] == 0
    assert player_banned_on(repo, int(test_case["player_id"]), "2026-09-12") is not None


def test_card_totals_weighted(repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:

    test_player = make_registered_player(repo, "Hot Head", alpha)
    for test_event_type, test_minute in (("yellow-card", 10), ("yellow-card", 55),
                               ("red-card", 56)):
        from tests.factories import record_event

        record_event(repo, fixture, alpha, test_event_type, test_minute, test_player)
    test_totals = card_totals(repo, setup)
    assert len(test_totals) == 1
    assert test_totals[0]["yellows"] == 2 and test_totals[0]["reds"] == 1
    assert test_totals[0]["points"] == 5


def test_refresh_suspensions_marks_served(repo: Repository, setup: dict, alpha: dict) -> None:

    test_player = make_registered_player(repo, "Hot Head", alpha)
    from tests.factories import make_suspension

    test_suspension = make_suspension(repo, test_player)
    test_fixtures = round_robin(repo, setup)
    # Alpha plays in both fixtures (two-team division, one round only is
    # one fixture; generate a second meeting manually a week later).
    test_first = test_fixtures[0]
    record_result(repo, test_first, 1, 0)
    test_completed = refresh_suspensions(repo, "2026-09-06")
    assert test_completed == 0
    test_row = repo.get("suspension", int(test_suspension["id"]))
    assert test_row["matches_served"] == 1 and test_row["status"] == "active"
    test_second = make_fixture(repo, setup, home_team_id=int(setup["teams"][1]["id"]),
        away_team_id=int(alpha["id"]), round_number=2,
        scheduled_on="2026-09-12")
    record_result(repo, test_second, 0, 2, recorded_on="2026-09-12")
    test_completed = refresh_suspensions(repo, "2026-09-13")
    assert test_completed == 1
    test_row = repo.get("suspension", int(test_suspension["id"]))
    assert test_row["matches_served"] == 2 and test_row["status"] == "served"


def test_points_deduction_needs_team(repo: Repository) -> None:
    league_setup(repo)
    player = make_player(repo, "Solo")
    case = report_case(repo, offence="dissent", reported_on="2026-09-06",
                       player_id=int(player["id"]))
    with refused("deduction_needs_team"):
        decide_case(repo, case, matches_banned=0, points_deducted=3)


def test_appeal_deadline_uses_stored_decision_and_no_repeat(repo: Repository) -> None:
    test_case = _decided_with_sanctions(repo)
    with refused("appeal_late"):
        lodge_appeal(repo, test_case, lodged_on="2026-10-01",
                     grounds="late without supplied date")
    with refused("appeal_decided_on_mismatch"):
        lodge_appeal(repo, test_case, lodged_on="2026-09-12",
                     grounds="wrong date", decided_on="2026-09-11")
    test_appeal = lodge_appeal(repo, test_case, fee_cents=1000)
    decide_appeal(repo, test_appeal, uphold=False)
    with refused("appeal_repeat"):
        lodge_appeal(repo, test_case, lodged_on="2026-09-14",
                     grounds="second bite")


def test_offence_fixture_does_not_serve_suspension(
        repo: Repository, setup: dict, alpha: dict) -> None:
    player = make_registered_player(repo, "Offender", alpha)
    offence_fixture = make_fixture(repo, setup, home_team_id=int(alpha["id"]),
        away_team_id=int(setup["teams"][1]["id"]), round_number=1,
        scheduled_on="2026-09-05")
    record_result(repo, offence_fixture, 1, 0, recorded_on="2026-09-05")
    case = make_case(repo, player, alpha, offence="violent-conduct",
                     fixture_id=int(offence_fixture["id"]))
    decide_case(repo, case, decided_on="2026-09-05", matches_banned=1)
    assert refresh_suspensions(repo, "2026-09-05") == 0
    suspension = repo.list_rows("suspension", status="active")[0]
    assert suspension["matches_served"] == 0


def test_deduction_does_not_leak_into_earlier_table(repo: Repository) -> None:
    setup, case = _case(repo, offence="ineligible-player")
    decide_case(repo, case, matches_banned=0, points_deducted=3,
                decided_on="2026-09-10")
    division_id = int(setup["division"]["id"])
    alpha_id = int(setup["teams"][0]["id"])
    before = {row["team_id"]: row for row in standings_on(repo, division_id, "2026-09-09")}
    after = {row["team_id"]: row for row in standings_on(repo, division_id, "2026-09-10")}
    assert before[alpha_id]["deducted"] == 0
    assert after[alpha_id]["deducted"] == 3
