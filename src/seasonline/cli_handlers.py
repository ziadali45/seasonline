"""Domain verb handlers: thin adapters from parsed args to domain calls.

No rules live here.  Each handler unpacks arguments, calls one domain
function, and returns its result for rendering.  Money args arrive already
parsed to integer cents by the CLI layer.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from seasonline import (
    domain_bookings,
    domain_compliance,
    domain_discipline,
    domain_eligibility,
    domain_fees,
    domain_integrity,
    domain_matchday,
    domain_officials,
    domain_operations,
    domain_payments,
    domain_playoffs,
    domain_results,
    domain_scheduling,
    domain_standings,
    domain_workflows,
    portability,
    reports,
)
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

Handler = Callable[[Repository, dict[str, Any], str, str], Any]


def _player_register(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return domain_eligibility.register_player(
        repo, player_id=a["player_id"], team_id=a["team_id"],
        registered_on=a["registered_on"], actor=actor, at=at,
        shirt_number=a.get("shirt_number"),
        consent_recorded=bool(a.get("consent_recorded")),
    )


def _registration_decide(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return domain_eligibility.decide_registration(
        repo, a["registration_id"], approve=bool(a.get("approve", True)),
        actor=actor, at=at, reason=a.get("reason") or "",
    )


def _player_eligibility(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=a["player_id"], team_id=a["team_id"],
        on=parse_date(a["on"], field="on"),
    )
    return {"eligible": not reasons, "reasons": reasons}


def _fixture_schedule(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return domain_scheduling.schedule_fixture(
        repo, division_id=a["division_id"], home_team_id=a["home_team_id"],
        away_team_id=a["away_team_id"], round_number=a["round_number"],
        scheduled_on=a["scheduled_on"], kickoff_at=a["kickoff_at"],
        actor=actor, at=at, venue_id=a.get("venue_id"), pitch=a.get("pitch") or 1,
    )


def _fixture_conflicts(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=a["division_id"], home_team_id=a["home_team_id"],
        away_team_id=a["away_team_id"], venue_id=a.get("venue_id"),
        pitch=a.get("pitch") or 1, scheduled_on=a["scheduled_on"],
        kickoff_at=a["kickoff_at"],
    )
    return {"clear": not conflicts, "conflicts": conflicts}


def _report_run(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    params = {key: a[key] for key in ("as_of", "division_id", "season_id", "team_id")
              if a.get(key) is not None}
    return reports.run_report(repo, a["name"], params)


def _integrity(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    rows = domain_integrity.run_checks(repo)
    summary = domain_integrity.check_summary(repo)
    return {"summary": summary, "checks": rows}


def _export(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return portability.write_bundle(repo, Path(a["path"]), exported_at=at)


def _import(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    result = portability.import_bundle(
        repo, portability.read_bundle(Path(a["path"])), actor=actor, at=at
    )
    if result["partial"]:
        raise RefusalError(
            "import_partial",
            f"imported with {len(result['failures'])} failed row(s): {result['failures']}",
        )
    return result


HANDLERS: dict[str, Handler] = {
    "player_register": _player_register,
    "registration_decide": _registration_decide,
    "registration_release": lambda repo, a, actor, at: domain_eligibility.release_player(
        repo, a["registration_id"], actor=actor, at=at, reason=a["reason"]),
    "player_eligibility": _player_eligibility,
    "team_squad": lambda repo, a, actor, at: domain_eligibility.squad(
        repo, a["team_id"], season_id=a["season_id"]),
    "team_roster_status": lambda repo, a, actor, at: domain_eligibility.roster_status(
        repo, a["team_id"], season_id=a["season_id"]),
    "fixture_schedule": _fixture_schedule,
    "fixture_conflicts": _fixture_conflicts,
    "division_round_robin": lambda repo, a, actor, at: domain_scheduling.generate_round_robin(
        repo, division_id=a["division_id"], first_round_on=a["first_round_on"],
        kickoff_at=a["kickoff_at"], actor=actor, at=at, double=bool(a.get("double")),
        venue_id=a.get("venue_id"), round_gap_days=a.get("round_gap_days") or 7),
    "fixture_postpone": lambda repo, a, actor, at: domain_scheduling.postpone_fixture(
        repo, a["fixture_id"], actor=actor, at=at, reason=a["reason"]),
    "fixture_reschedule": lambda repo, a, actor, at: domain_scheduling.reschedule_fixture(
        repo, a["fixture_id"], scheduled_on=a["scheduled_on"],
        kickoff_at=a["kickoff_at"], actor=actor, at=at,
        venue_id=a.get("venue_id"), pitch=a.get("pitch")),
    "fixture_cancel": lambda repo, a, actor, at: domain_scheduling.cancel_fixture(
        repo, a["fixture_id"], actor=actor, at=at, reason=a["reason"]),
    "result_record": lambda repo, a, actor, at: domain_results.record_result(
        repo, a["fixture_id"], home_score=a["home_score"], away_score=a["away_score"],
        recorded_on=a["recorded_on"], actor=actor, at=at,
        attendance=a.get("attendance"), home_half_score=a.get("home_half_score"),
        away_half_score=a.get("away_half_score"), notes=a.get("notes") or ""),
    "event_record": lambda repo, a, actor, at: domain_results.record_event(
        repo, a["fixture_id"], team_id=a["team_id"], event_type=a["event_type"],
        minute=a["minute"], actor=actor, at=at, player_id=a.get("player_id"),
        detail=a.get("detail") or ""),
    "result_verify": lambda repo, a, actor, at: domain_results.verify_result(
        repo, a["result_id"], actor=actor, at=at),
    "result_dispute": lambda repo, a, actor, at: domain_results.dispute_result(
        repo, a["result_id"], actor=actor, at=at, reason=a["reason"]),
    "result_void": lambda repo, a, actor, at: domain_results.void_result(
        repo, a["result_id"], actor=actor, at=at, reason=a["reason"]),
    "fixture_forfeit": lambda repo, a, actor, at: domain_results.forfeit_fixture(
        repo, a["fixture_id"], forfeiting_team_id=a["forfeiting_team_id"],
        recorded_on=a["recorded_on"], actor=actor, at=at, reason=a["reason"]),
    "fixture_abandon": lambda repo, a, actor, at: domain_results.abandon_fixture(
        repo, a["fixture_id"], actor=actor, at=at, reason=a["reason"]),
    "standings": lambda repo, a, actor, at: domain_standings.standings(
        repo, a["division_id"], as_of=a["as_of"]),
    "team_form": lambda repo, a, actor, at: domain_standings.team_form(
        repo, a["team_id"], as_of=a["as_of"], limit=a.get("limit") or 5),
    "case_report": lambda repo, a, actor, at: domain_discipline.report_case(
        repo, offence=a["offence"], reported_on=a["reported_on"], actor=actor, at=at,
        player_id=a.get("player_id"), team_id=a.get("team_id"),
        fixture_id=a.get("fixture_id"), description=a.get("description") or ""),
    "case_charge": lambda repo, a, actor, at: domain_discipline.charge_case(
        repo, a["case_id"], actor=actor, at=at, hearing_on=a.get("hearing_on")),
    "case_decide": lambda repo, a, actor, at: domain_discipline.decide_case(
        repo, a["case_id"], actor=actor, at=at, decided_on=a["decided_on"],
        matches_banned=a.get("matches_banned"), fine_cents=a.get("fine") or 0,
        points_deducted=a.get("points_deducted") or 0, notes=a.get("notes") or ""),
    "case_dismiss": lambda repo, a, actor, at: domain_discipline.dismiss_case(
        repo, a["case_id"], actor=actor, at=at, reason=a["reason"]),
    "case_card_totals": lambda repo, a, actor, at: domain_discipline.card_totals(
        repo, season_id=a["season_id"]),
    "appeal_lodge": lambda repo, a, actor, at: domain_discipline.lodge_appeal(
        repo, a["case_id"], lodged_on=a["lodged_on"], grounds=a["grounds"],
        actor=actor, at=at, fee_cents=a.get("fee") or 0),
    "appeal_decide": lambda repo, a, actor, at: domain_discipline.decide_appeal(
        repo, a["appeal_id"], uphold=bool(a.get("uphold", True)),
        actor=actor, at=at, notes=a.get("notes") or ""),
    "suspension_refresh": lambda repo, a, actor, at: {
        "completed": domain_discipline.refresh_suspensions(
            repo, as_of=a["as_of"], actor=actor, at=at)},
    "player_banned": lambda repo, a, actor, at: {
        "banned": domain_discipline.player_banned_on(
            repo, a["player_id"], on=a["on"]) is not None,
        "suspension": domain_discipline.player_banned_on(
            repo, a["player_id"], on=a["on"])},
    "invoice_create": lambda repo, a, actor, at: domain_fees.create_invoice(
        repo, season_id=a["season_id"], issued_on=a["issued_on"],
        description=a["description"], actor=actor, at=at, team_id=a.get("team_id"),
        player_id=a.get("player_id"), due_on=a.get("due_on"),
        fee_schedule_id=a.get("fee_schedule_id")),
    "invoice_add_line": lambda repo, a, actor, at: domain_fees.add_invoice_line(
        repo, a["invoice_id"], description=a["description"], quantity=a["quantity"],
        unit_cents=a["unit"], actor=actor, at=at),
    "invoice_issue": lambda repo, a, actor, at: domain_fees.issue_invoice(
        repo, a["invoice_id"], actor=actor, at=at, as_of=a["as_of"]),
    "fees_generate": lambda repo, a, actor, at: domain_fees.generate_team_fees(
        repo, fee_schedule_id=a["fee_schedule_id"], issued_on=a["issued_on"],
        actor=actor, at=at),
    "payment_record": lambda repo, a, actor, at: domain_payments.record_payment(
        repo, received_on=a["received_on"], amount_cents=a["amount"],
        actor=actor, at=at, team_id=a.get("team_id"), player_id=a.get("player_id"),
        invoice_id=a.get("invoice_id"), method=a.get("method") or "bank-transfer",
        reference=a.get("reference") or ""),
    "payment_allocate": lambda repo, a, actor, at: domain_payments.allocate_payment(
        repo, a["payment_id"], actor=actor, at=at, as_of=a["as_of"],
        invoice_id=a.get("invoice_id")),
    "payment_reverse": lambda repo, a, actor, at: domain_payments.reverse_payment(
        repo, a["payment_id"], actor=actor, at=at, reason=a["reason"],
        as_of=a["as_of"]),
    "credit_issue": lambda repo, a, actor, at: domain_payments.issue_credit_note(
        repo, a["invoice_id"], amount_cents=a["amount"], issued_on=a["issued_on"],
        reason=a["reason"], actor=actor, at=at),
    "invoice_void": lambda repo, a, actor, at: domain_payments.void_invoice(
        repo, a["invoice_id"], actor=actor, at=at, reason=a["reason"]),
    "fees_late": lambda repo, a, actor, at: domain_payments.apply_late_fees(
        repo, as_of=a["as_of"], actor=actor, at=at),
    "arrears": lambda repo, a, actor, at: domain_payments.arrears(repo, as_of=a["as_of"]),
    "official_assign": lambda repo, a, actor, at: domain_officials.assign_official(
        repo, fixture_id=a["fixture_id"], official_id=a["official_id"],
        assignment_role=a["assignment_role"], actor=actor, at=at,
        fee_cents=a.get("fee") or 0, travel_km=a.get("travel_km") or 0),
    "assignment_respond": lambda repo, a, actor, at: domain_officials.respond_assignment(
        repo, a["assignment_id"], accept=bool(a.get("accept", True)),
        actor=actor, at=at, on=a["on"], reason=a.get("reason") or ""),
    "assignment_complete": lambda repo, a, actor, at: domain_officials.complete_assignment(
        repo, a["assignment_id"], actor=actor, at=at, no_show=bool(a.get("no_show"))),
    "official_unassigned": lambda repo, a, actor, at: domain_officials.unassigned_fixtures(
        repo, division_id=a["division_id"], as_of=a["as_of"]),
    "bracket_create": lambda repo, a, actor, at: domain_playoffs.create_bracket(
        repo, division_id=a["division_id"], name=a["name"], seeds=a["seeds"],
        actor=actor, at=at, legs=a.get("legs") or 1),
    "bracket_seed": lambda repo, a, actor, at: domain_playoffs.seed_bracket(
        repo, a["bracket_id"], as_of=a["as_of"], actor=actor, at=at),
    "bracket_winner": lambda repo, a, actor, at: domain_playoffs.record_slot_winner(
        repo, a["slot_id"], winner_team_id=a["winner_team_id"], actor=actor, at=at),
    "bracket_show": lambda repo, a, actor, at: domain_playoffs.bracket_view(
        repo, a["bracket_id"]),
    "communication_send": lambda repo, a, actor, at: domain_operations.send_communication(
        repo, a["communication_id"], sent_on=a["sent_on"], actor=actor, at=at),
    "transfer_request": lambda repo, a, actor, at: domain_operations.request_transfer(
        repo, player_id=a["player_id"], to_team_id=a["to_team_id"],
        requested_on=a["requested_on"], actor=actor, at=at,
        fee_cents=a.get("fee") or 0, reason=a.get("reason") or ""),
    "transfer_decide": lambda repo, a, actor, at: domain_operations.decide_transfer(
        repo, a["transfer_id"], approve=bool(a.get("approve", True)),
        actor=actor, at=at, effective_on=a.get("effective_on"),
        reason=a.get("reason") or ""),
    "waitlist_offer": lambda repo, a, actor, at: domain_operations.offer_waitlist_place(
        repo, a["entry_id"], offered_on=a["offered_on"], actor=actor, at=at,
        offer_days=a.get("offer_days") or 7,
        division_capacity=a.get("division_capacity")),
    "waitlist_respond": lambda repo, a, actor, at: domain_operations.respond_waitlist_offer(
        repo, a["entry_id"], accept=bool(a.get("accept", True)), on=a["on"],
        actor=actor, at=at, short_name=a.get("short_name") or ""),
    "booking_request": lambda repo, a, actor, at: domain_bookings.request_booking(
        repo, venue_id=a["venue_id"], booked_on=a["booked_on"],
        starts_at=a["starts_at"], ends_at=a["ends_at"], actor=actor, at=at,
        pitch=a.get("pitch") or 1, purpose=a.get("purpose") or "",
        cost_cents=a.get("cost") or 0),
    "booking_confirm": lambda repo, a, actor, at: domain_bookings.confirm_booking(
        repo, a["booking_id"], actor=actor, at=at),
    "booking_cancel": lambda repo, a, actor, at: domain_bookings.cancel_booking(
        repo, a["booking_id"], actor=actor, at=at, reason=a["reason"]),
    "document_refresh": lambda repo, a, actor, at: domain_compliance.refresh_documents(
        repo, as_of=a["as_of"], actor=actor, at=at,
        warn_days=int(a["warn_days"]) if a.get("warn_days") is not None else 30),
    "clearance_record": lambda repo, a, actor, at: domain_compliance.record_clearance(
        repo, player_id=a["player_id"], cleared_on=a["cleared_on"],
        expires_on=a["expires_on"], actor=actor, at=at,
        provider=a.get("provider") or "",
        clearance_type=a.get("clearance_type") or "full",
        restrictions=a.get("restrictions") or ""),
    "clearance_missing": lambda repo, a, actor, at: (
        domain_compliance.players_without_clearance(
            repo, season_id=a["season_id"], as_of=a["as_of"])),
    "clearance_revoke": lambda repo, a, actor, at: domain_compliance.revoke_clearance(
        repo, a["clearance_id"], actor=actor, at=at, reason=a["reason"]),
    "award_shortlist": lambda repo, a, actor, at: domain_workflows.shortlist_award(
        repo, a["award_id"], actor=actor, at=at),
    "award_decide": lambda repo, a, actor, at: domain_workflows.decide_award(
        repo, a["award_id"], awarded_on=a["awarded_on"], actor=actor, at=at,
        player_id=a.get("player_id"), team_id=a.get("team_id"),
        citation=a.get("citation") or ""),
    "kit_issue": lambda repo, a, actor, at: domain_workflows.issue_kit(
        repo, a["kit_item_id"], quantity=a["quantity"], actor=actor, at=at),
    "kit_return": lambda repo, a, actor, at: domain_workflows.return_kit(
        repo, a["kit_item_id"], quantity=a["quantity"], actor=actor, at=at,
        damaged=a.get("damaged") or 0),
    "incident_resolve": lambda repo, a, actor, at: (
        domain_workflows.resolve_incident(
            repo, a["incident_id"], resolution=a["resolution"],
            actor=actor, at=at)),
    "task_complete": lambda repo, a, actor, at: domain_workflows.complete_task(
        repo, a["task_id"], actor=actor, at=at),
    "task_overdue": lambda repo, a, actor, at: domain_workflows.overdue_tasks(
        repo, as_of=a["as_of"]),
    "fixture_readiness": lambda repo, a, actor, at: (
        domain_matchday.fixture_readiness(
            repo, a["fixture_id"], as_of=a["as_of"])),
    "fixture_confirm": lambda repo, a, actor, at: domain_matchday.confirm_fixture(
        repo, a["fixture_id"], as_of=a["as_of"], actor=actor, at=at),
    "fees_generate_players": lambda repo, a, actor, at: (
        domain_fees.generate_player_fees(
            repo, fee_schedule_id=a["fee_schedule_id"],
            issued_on=a["issued_on"], actor=actor, at=at)),
    "division_outcomes": lambda repo, a, actor, at: (
        domain_standings.season_outcomes(
            repo, a["division_id"], as_of=a["as_of"])),
    "official_statement": lambda repo, a, actor, at: (
        domain_officials.official_statement(
            repo, a["official_id"], season_id=a["season_id"])),
    "team_statement": lambda repo, a, actor, at: domain_payments.team_statement(
        repo, a["team_id"], season_id=a["season_id"], as_of=a["as_of"]),
    "integrity_check": _integrity,
    "report_run": _report_run,
    "report_list": lambda repo, a, actor, at: [
        {"report": report.name, "description": report.description,
         "params": ", ".join(report.params)} for report in reports.REPORTS],
    "export": _export,
    "import": _import,
}
