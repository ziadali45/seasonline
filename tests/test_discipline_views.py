"""Live discipline views: scope, sanctions, accumulation, appeals."""

from __future__ import annotations

from seasonline import (
    discipline_process,
    discipline_views,
    domain_discipline,
    domain_scheduling,
)
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    charge_case,
    decide_case,
    division_id,
    make_case,
    make_division,
    make_player,
    make_team,
    record_event,
    record_result,
    register_for,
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
    register_for(repo, player, alpha)
    first = _fixture(repo, setup, division_id(setup),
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
    league = _fixture(repo, setup, division_id(setup),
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
    # No further Premier fixture is scheduled, so the return date is
    # honestly unknown; the stored counter has not been refreshed yet.
    assert (detail["scheduled_counting_fixtures"],
            detail["projected_served_on"], detail["return_date_known"],
            detail["serving_drift"]) == (0, None, False, True)
    # Scheduling the next Premier fixture projects completion onto it;
    # a Reserve fixture the same week does not count toward the ban.
    _fixture(repo, setup, int(second_division["id"]),
             int(delta["id"]), int(gamma["id"]), "2026-09-26", 2, pitch=2)
    return_fixture = _fixture(repo, setup, division_id(setup),
                              int(alpha["id"]), int(beta["id"]),
                              "2026-10-03", 3)
    projected = discipline_views.player_suspension_scope(
        repo, int(player["id"]), on="2026-09-20")
    projected_detail = projected["active_suspensions"][0]
    assert (projected_detail["scheduled_counting_fixtures"],
            projected_detail["projected_served_on"],
            projected_detail["return_date_known"]) == (1, "2026-10-03", True)
    assert projected_detail["next_counting_fixture"]["fixture_id"] == (
        return_fixture["id"])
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
    from seasonline.errors import InputError
    from tests.factories import refused

    player = make_player(repo, "Card Magnet")
    register_for(repo, player, alpha)
    season_id = int(setup["season"]["id"])
    for index, on in enumerate(
            ("2026-09-05", "2026-09-12", "2026-09-19", "2026-09-26")):
        fixture_row = _fixture(repo, setup, division_id(setup),
                               int(alpha["id"]), int(beta["id"]), on, index + 1)
        record_event(repo, fixture_row, alpha, "yellow-card",
                     30 + index, player)
    preview = discipline_views.player_card_accumulation(
        repo, int(player["id"]), season_id=season_id)
    assert (preview["yellows"], preview["yellow_bans_outstanding"],
            preview["cards_to_next_ban"], preview["applied"]) == (4, 0, 1, False)
    fifth = _fixture(repo, setup, division_id(setup),
                     int(beta["id"]), int(alpha["id"]), "2026-10-03", 5)
    record_event(repo, fifth, alpha, "yellow-card", 44, player)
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
    window = discipline_process.case_appeal_window(
        repo, int(case["id"]), decided_on="2026-09-11", as_of="2026-09-18")
    assert (window["appeal_deadline"], window["open"],
            window["days_remaining"]) == ("2026-09-18", True, 0)
    assert (window["points_deducted"], window["fines_at_stake_cents"],
            len(window["active_suspensions"]),
            window["appeal_already_open"]) == (2, 15000, 1, False)
    # Both outcomes in the same units: upheld lifts the 3-match ban,
    # waives the 15000-cent fine and restores the 2 points; rejected
    # changes nothing and the full sanction still stands.
    assert window["if_upheld"] == {
        "suspensions_lifted": 1, "matches_remaining_waived": 3,
        "fine_waived_cents": 15000, "points_restored": 2}
    assert window["if_rejected"] == {
        "suspensions_lifted": 0, "matches_remaining_waived": 0,
        "fine_waived_cents": 0, "points_restored": 0,
        "matches_still_to_serve": 3, "fine_still_payable_cents": 15000,
        "points_still_deducted": 2}
    closed = discipline_process.case_appeal_window(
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
    reopened = discipline_process.case_appeal_window(
        repo, int(case["id"]), decided_on="2026-09-11", as_of="2026-09-18")
    assert reopened["appeal_already_open"] is True


def test_hearing_board_notice_conflicts_and_charge_refusal(repo: Repository,
                                                           alpha: dict,
                                                           beta: dict) -> None:
    from tests.factories import refused

    hearing_player = make_player(repo, "Hearing Player")
    first_case = make_case(repo, hearing_player, alpha, offence="dissent",
                      reported_on="2026-09-01")
    charge_case(repo, first_case)
    second_case = make_case(repo, hearing_player, alpha, offence="abusive-language",
                       reported_on="2026-09-08")
    with refused("hearing_conflict", message="already has a hearing"):
        charge_case(repo, second_case)
    charge_case(repo, second_case, hearing_on="2026-09-11")
    other_player = make_player(repo, "Short Notice")
    third_case = make_case(repo, other_player, beta, offence="spitting",
                      reported_on="2026-09-08")
    charge_case(repo, third_case)
    board = discipline_process.case_hearing_board(repo, on="2026-09-10")
    assert (board["hearing_count"], board["ready_count"],
            board["conflicted_subjects"]) == (2, 1, [])
    by_offence = {row["offence"]: row for row in board["hearings"]}
    assert (by_offence["dissent"]["notice_days"],
            by_offence["dissent"]["ready"]) == (9, True)
    assert by_offence["spitting"]["issues"] == ["notice_short:2<7"]
    empty = discipline_process.case_hearing_board(repo, on="2026-09-12")
    assert (empty["hearing_count"], empty["hearings"]) == (0, [])
