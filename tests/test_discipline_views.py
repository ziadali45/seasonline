"""Live discipline views: scope, sanctions, accumulation, appeals."""

from __future__ import annotations

from seasonline import discipline_views, domain_discipline, domain_scheduling
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    decide_case,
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
    outcome = decide_case(repo, case, decided_on="2026-09-07",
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
    decide_case(repo, prior, decided_on="2026-09-08", matches_banned=1,
                fine_cents=2500)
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


def test_card_accumulation_preview_apply_idempotent(repo: Repository,
                                                    setup: dict, alpha: dict,
                                                    beta: dict) -> None:
    from seasonline import domain_results
    from seasonline.errors import InputError
    from tests.factories import refused

    player = make_player(repo, "Card Magnet")
    register_approved(repo, int(player["id"]), int(alpha["id"]))
    season_id = int(setup["season"]["id"])
    for index, on in enumerate(
            ("2026-09-05", "2026-09-12", "2026-09-19", "2026-09-26")):
        fixture_row = _fixture(repo, setup, int(setup["division"]["id"]),
                               int(alpha["id"]), int(beta["id"]), on, index + 1)
        domain_results.record_event(
            repo, int(fixture_row["id"]), team_id=int(alpha["id"]),
            event_type="yellow-card", minute=30 + index, actor=ACTOR, at=AT,
            player_id=int(player["id"]))
    preview = discipline_views.player_card_accumulation(
        repo, int(player["id"]), season_id=season_id)
    assert (preview["yellows"], preview["yellow_bans_outstanding"],
            preview["cards_to_next_ban"], preview["applied"]) == (4, 0, 1, False)
    fifth = _fixture(repo, setup, int(setup["division"]["id"]),
                     int(beta["id"]), int(alpha["id"]), "2026-10-03", 5)
    domain_results.record_event(
        repo, int(fifth["id"]), team_id=int(alpha["id"]),
        event_type="yellow-card", minute=44, actor=ACTOR, at=AT,
        player_id=int(player["id"]))
    with refused("accumulation_date_required", InputError):
        discipline_views.player_card_accumulation(
            repo, int(player["id"]), season_id=season_id, apply=True,
            actor=ACTOR, at=AT)
    applied = discipline_views.player_card_accumulation(
        repo, int(player["id"]), season_id=season_id, apply=True,
        on="2026-10-04", actor=ACTOR, at=AT)
    assert (applied["yellows"], applied["yellow_bans_earned"],
            applied["yellow_bans_outstanding"], applied["fine_cents"],
            applied["applied"]) == (5, 1, 1, 2500, True)
    suspension = repo.get("suspension", int(applied["created_suspension_id"]))
    assert (suspension["matches_banned"], suspension["starts_on"],
            suspension["status"]) == (1, "2026-10-04", "active")
    again = discipline_views.player_card_accumulation(
        repo, int(player["id"]), season_id=season_id, apply=True,
        on="2026-10-05", actor=ACTOR, at=AT)
    assert (again["yellow_bans_issued"], again["yellow_bans_outstanding"],
            again["applied"]) == (1, 0, False)


def test_appeal_window_deadline_and_late_lodge(repo: Repository,
                                               alpha: dict) -> None:
    from tests.factories import refused

    player = make_player(repo, "Appealing Player")
    case = make_case(repo, player, alpha, offence="violent-conduct")
    decide_case(repo, case, decided_on="2026-09-11", matches_banned=3,
                fine_cents=15000, points_deducted=2)
    # Decided Friday 2026-09-11; five working days -> Friday 2026-09-18.
    window = discipline_views.case_appeal_window(
        repo, int(case["id"]), decided_on="2026-09-11", as_of="2026-09-18")
    assert (window["appeal_deadline"], window["open"],
            window["days_remaining"]) == ("2026-09-18", True, 0)
    assert (window["points_deducted"], window["fines_at_stake_cents"],
            len(window["active_suspensions"]),
            window["appeal_already_open"]) == (2, 15000, 1, False)
    closed = discipline_views.case_appeal_window(
        repo, int(case["id"]), decided_on="2026-09-11", as_of="2026-09-19")
    assert (closed["open"], closed["days_remaining"]) == (False, -1)
    with refused("appeal_late", message="after deadline 2026-09-18"):
        domain_discipline.lodge_appeal(
            repo, int(case["id"]), lodged_on="2026-09-19",
            grounds="new video evidence", actor=ACTOR, at=AT,
            decided_on="2026-09-11")
    appeal = domain_discipline.lodge_appeal(
        repo, int(case["id"]), lodged_on="2026-09-18",
        grounds="new video evidence", actor=ACTOR, at=AT,
        decided_on="2026-09-11", fee_cents=1000)
    assert appeal["status"] == "lodged"
    reopened = discipline_views.case_appeal_window(
        repo, int(case["id"]), decided_on="2026-09-11", as_of="2026-09-18")
    assert reopened["appeal_already_open"] is True
