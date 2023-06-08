import pytest

from seasonline import domain_discipline
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_player


def _case(repo: Repository, offence: str = "violent-conduct") -> tuple[dict, dict]:
    setup = league_setup(repo)
    player = make_player(repo, "Hot Head")
    case = domain_discipline.report_case(
        repo, offence=offence, reported_on="2026-09-06", actor=ACTOR, at=AT,
        player_id=int(player["id"]), team_id=int(setup["teams"][0]["id"]),
    )
    return setup, case | {"player_id": player["id"]}


def test_report_needs_subject(repo: Repository) -> None:
    with pytest.raises(InputError) as caught:
        domain_discipline.report_case(
            repo, offence="dissent", reported_on="2026-09-06",
            actor=ACTOR, at=AT,
        )
    assert caught.value.code == "case_subject"


def test_decide_applies_default_ban_and_fine(repo: Repository) -> None:
    _setup, case = _case(repo)
    domain_discipline.charge_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, hearing_on="2026-09-10"
    )
    outcome = domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10",
        fine_cents=5000,
    )
    assert outcome["matches_banned"] == 3  # violent-conduct default
    suspension = outcome["suspension"]
    assert suspension is not None and suspension["status"] == "active"
    assert suspension["starts_on"] == "2026-09-10"
    fine = outcome["fine"]
    assert fine is not None and fine["amount_cents"] == 5000
    assert fine["status"] == "imposed"
    banned = domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-12"
    )
    assert banned is not None and banned["matches_banned"] == 3
    assert domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-01"
    ) is None


def test_decide_explicit_ban_and_deduction(repo: Repository) -> None:
    setup, case = _case(repo, offence="ineligible-player")
    outcome = domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10",
        matches_banned=0, points_deducted=3,
    )
    assert outcome["suspension"] is None
    decided = repo.get("discipline-case", int(case["id"]))
    assert decided["points_deducted"] == 3
    assert decided["team_id"] == setup["teams"][0]["id"]


def test_dismiss_and_closed_case_refusals(repo: Repository) -> None:
    _setup, case = _case(repo, offence="dissent")
    dismissed = domain_discipline.dismiss_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, reason="mistaken identity"
    )
    assert dismissed["status"] == "dismissed"
    with pytest.raises(RefusalError) as caught:
        domain_discipline.decide_case(
            repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10"
        )
    assert caught.value.code == "case_not_decidable"


def _decided_with_sanctions(repo: Repository) -> dict:
    _setup, case = _case(repo)
    domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10",
        fine_cents=5000, points_deducted=2,
    )
    return case


def test_appeal_upheld_lifts_and_waives(repo: Repository) -> None:
    case = _decided_with_sanctions(repo)
    appeal = domain_discipline.lodge_appeal(
        repo, int(case["id"]), lodged_on="2026-09-12",
        grounds="video shows no contact", actor=ACTOR, at=AT, fee_cents=1000,
    )
    with pytest.raises(RefusalError) as caught:
        domain_discipline.lodge_appeal(
            repo, int(case["id"]), lodged_on="2026-09-13",
            grounds="second appeal", actor=ACTOR, at=AT,
        )
    assert caught.value.code in ("appeal_open", "appeal_needs_decision")
    outcome = domain_discipline.decide_appeal(
        repo, int(appeal["id"]), uphold=True, actor=ACTOR, at=AT
    )
    assert outcome["suspensions_lifted"] == 1
    assert outcome["fines_waived"] == 1
    decided = repo.get("discipline-case", int(case["id"]))
    assert decided["points_deducted"] == 0
    assert domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-12"
    ) is None


def test_appeal_rejected_keeps_sanctions(repo: Repository) -> None:
    case = _decided_with_sanctions(repo)
    appeal = domain_discipline.lodge_appeal(
        repo, int(case["id"]), lodged_on="2026-09-12",
        grounds="please reconsider", actor=ACTOR, at=AT,
    )
    outcome = domain_discipline.decide_appeal(
        repo, int(appeal["id"]), uphold=False, actor=ACTOR, at=AT
    )
    assert outcome["suspensions_lifted"] == 0
    assert outcome["fines_waived"] == 0
    assert domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-12"
    ) is not None


def test_card_totals_weighted(repo: Repository, setup: dict) -> None:
    from seasonline import domain_results
    from tests.factories import make_fixture, register_approved

    alpha = setup["teams"][0]
    player = make_player(repo, "Hot Head")
    register_approved(repo, int(player["id"]), int(alpha["id"]))
    fixture = make_fixture(repo, setup)
    for event_type, minute in (("yellow-card", 10), ("yellow-card", 55),
                               ("red-card", 56)):
        domain_results.record_event(
            repo, int(fixture["id"]), team_id=int(alpha["id"]),
            event_type=event_type, minute=minute, actor=ACTOR, at=AT,
            player_id=int(player["id"]),
        )
    totals = domain_discipline.card_totals(
        repo, season_id=int(setup["season"]["id"])
    )
    assert len(totals) == 1
    assert totals[0]["yellows"] == 2 and totals[0]["reds"] == 1
    assert totals[0]["points"] == 5


def test_refresh_suspensions_marks_served(
    repo: Repository, setup: dict
) -> None:
    from seasonline import domain_results, domain_scheduling
    from tests.factories import make_player, register_approved

    alpha = setup["teams"][0]
    player = make_player(repo, "Hot Head")
    register_approved(repo, int(player["id"]), int(alpha["id"]))
    suspension = repo.create("suspension", {
        "player_id": player["id"], "starts_on": "2026-09-01",
        "matches_banned": 2, "reason": "violent conduct",
    }, actor=ACTOR, at=AT, status="active")
    fixtures = domain_scheduling.generate_round_robin(
        repo, division_id=int(setup["division"]["id"]),
        first_round_on="2026-09-05", kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]),
    )
    # Alpha plays in both fixtures (two-team division, one round only is
    # one fixture; generate a second meeting manually a week later).
    first = fixtures[0]
    domain_results.record_result(
        repo, int(first["id"]), home_score=1, away_score=0,
        recorded_on="2026-09-05", actor=ACTOR, at=AT,
    )
    completed = domain_discipline.refresh_suspensions(
        repo, as_of="2026-09-06", actor=ACTOR, at=AT
    )
    assert completed == 0
    row = repo.get("suspension", int(suspension["id"]))
    assert row["matches_served"] == 1 and row["status"] == "active"
    second = domain_scheduling.schedule_fixture(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(setup["teams"][1]["id"]),
        away_team_id=int(alpha["id"]), round_number=2,
        scheduled_on="2026-09-12", kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]),
    )
    domain_results.record_result(
        repo, int(second["id"]), home_score=0, away_score=2,
        recorded_on="2026-09-12", actor=ACTOR, at=AT,
    )
    completed = domain_discipline.refresh_suspensions(
        repo, as_of="2026-09-13", actor=ACTOR, at=AT
    )
    assert completed == 1
    row = repo.get("suspension", int(suspension["id"]))
    assert row["matches_served"] == 2 and row["status"] == "served"
