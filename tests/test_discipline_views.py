"""Live discipline views: scope, sanctions, accumulation, appeals."""

from __future__ import annotations

from seasonline import discipline_views, domain_discipline, domain_scheduling
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    make_case,
    make_division,
    make_player,
    make_team,
    record_result,
    register_approved,
)


def _fixture(repo: Repository, setup: dict, division_id: int, home: int,
             away: int, on: str, round_number: int, pitch: int = 1) -> dict:
    return domain_scheduling.schedule_fixture(
        repo, division_id=division_id, home_team_id=home, away_team_id=away,
        round_number=round_number, scheduled_on=on, kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]), pitch=pitch)


def test_suspension_scope_counts_only_case_division(repo: Repository,
                                                    setup: dict,
                                                    alpha: dict,
                                                    beta: dict) -> None:
    player = make_player(repo, "Scoped Player")
    register_approved(repo, int(player["id"]), int(alpha["id"]))
    first = _fixture(repo, setup, int(setup["division"]["id"]),
                     int(alpha["id"]), int(beta["id"]), "2026-09-05", 1)
    record_result(repo, first, 1, 0)
    case = domain_discipline.report_case(
        repo, offence="violent-conduct", reported_on="2026-09-06",
        actor=ACTOR, at=AT, player_id=int(player["id"]),
        team_id=int(alpha["id"]), fixture_id=int(first["id"]))
    outcome = domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-07",
        matches_banned=2)
    assert outcome["suspension"] is not None
    # Player also turns out in a second division (stored registration);
    # that competition's played fixture must not serve this ban.
    second_division = make_division(repo, int(setup["season"]["id"]),
                                    name="Reserve", tier=2)
    gamma = make_team(repo, int(second_division["id"]), "Gamma")
    delta = make_team(repo, int(second_division["id"]), "Delta")
    repo.create("registration", {
        "player_id": player["id"], "team_id": gamma["id"],
        "season_id": setup["season"]["id"], "registered_on": "2026-08-15",
        "consent_recorded": True}, actor=ACTOR, at=AT, status="approved")
    reserve = _fixture(repo, setup, int(second_division["id"]),
                       int(gamma["id"]), int(delta["id"]), "2026-09-12", 1,
                       pitch=2)
    record_result(repo, reserve, 2, 0, recorded_on="2026-09-12")
    league = _fixture(repo, setup, int(setup["division"]["id"]),
                      int(beta["id"]), int(alpha["id"]), "2026-09-19", 2)
    record_result(repo, league, 0, 1, recorded_on="2026-09-19")
    view = discipline_views.player_suspension_scope(
        repo, int(player["id"]), on="2026-09-20")
    assert view["banned"] is True and view["total_remaining"] == 1
    detail = view["active_suspensions"][0]
    assert (detail["scope"], detail["scope_division"],
            detail["matches_banned"], detail["matches_served"],
            detail["remaining"], detail["over_served"]) == (
        "division", "Premier", 2, 1, 1, False)
    assert [row["fixture_id"] for row in detail["served_fixtures"]] == [
        league["id"]]
    completed = domain_discipline.refresh_suspensions(
        repo, as_of="2026-09-20", actor=ACTOR, at=AT)
    assert completed == 0
    stored = repo.get("suspension", int(detail["suspension_id"]))
    assert (stored["matches_served"], stored["status"]) == (1, "active")


def test_sanction_preview_repeat_escalation_and_plea(repo: Repository,
                                                     setup: dict,
                                                     alpha: dict) -> None:
    player = make_player(repo, "Repeat Offender")
    prior = make_case(repo, player, alpha)
    domain_discipline.decide_case(
        repo, int(prior["id"]), actor=ACTOR, at=AT, decided_on="2026-09-08",
        matches_banned=1, fine_cents=2500)
    current = make_case(repo, player, alpha, offence="violent-conduct",
                        reported_on="2026-10-03")
    preview = discipline_views.case_sanction_preview(
        repo, int(current["id"]), plea_stage="at_charge")
    assert (preview["tariff_code"], preview["tariff_available"],
            preview["prior_count"]) == ("violent_conduct", True, 1)
    assert preview["base_tariff"] == {"matches": 3, "fine_cents": 15000,
                                      "points": 0}
    # One prior: x1.5 fine, +1 match; early plea: -30% fine, -1 match.
    assert preview["escalated"] == {"matches": 4, "fine_cents": 22500,
                                    "points": 0, "multiplier_bp": 15000,
                                    "prior_count": 1}
    assert preview["plea"] == {"stage": "at_charge", "discount_bp": 3000,
                               "fine_payable_cents": 15750,
                               "matches_after_plea": 3}
    assert [row["offence"] for row in preview["prior_decided_cases"]] == [
        "dissent"]


def test_sanction_preview_unmapped_offence(repo: Repository, alpha: dict) -> None:
    player = make_player(repo, "Second Yellow")
    case = make_case(repo, player, alpha, offence="second-yellow")
    preview = discipline_views.case_sanction_preview(repo, int(case["id"]))
    assert (preview["tariff_available"], preview["tariff_code"],
            preview["domain_default_ban"], preview["base_tariff"],
            preview["escalated"], preview["plea"]) == (
        False, None, 1, None, None, None)
