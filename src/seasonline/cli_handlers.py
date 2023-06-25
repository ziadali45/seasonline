"""Domain verb handlers: thin adapters from parsed args to domain calls.

No rules live here.  Each handler unpacks arguments, calls one domain
function, and returns its result for rendering.  Money args arrive already
parsed to integer cents by the CLI layer.
"""

from __future__ import annotations

import inspect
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

# CLI flag name for a domain parameter when the two differ (money flags are
# short at the edge, explicit cents in the domain).
_ARG_ALIASES = {"amount_cents": "amount", "cost_cents": "cost",
                "fee_cents": "fee", "fine_cents": "fine", "unit_cents": "unit"}

# Domain functions bound declaratively below; tests audit every binding
# against the verb registry so a renamed flag cannot silently mis-bind.
BOUND: dict[str, Callable[..., Any]] = {}


def bind(name: str, func: Callable[..., Any]) -> Handler:
    """Adapt a domain function to a handler by parameter name.

    ``repo``/``actor``/``at`` are injected; every other parameter reads the
    same-named CLI argument (or its alias above).  A missing/None argument
    falls back to the parameter default, and a falsy argument falls back
    when the default is a meaningful non-empty value (pitch, limit, legs),
    matching the hand-written adapters this replaces.
    """
    BOUND[name] = func
    params = [item for item in inspect.signature(func).parameters.values()
              if item.name not in ("repo", "actor", "at")]

    def handler(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
        kwargs: dict[str, Any] = {}
        signature = inspect.signature(func).parameters
        if "actor" in signature:
            kwargs["actor"] = actor
        if "at" in signature:
            kwargs["at"] = at
        for param in params:
            flag = _ARG_ALIASES.get(param.name, param.name)
            value = a.get(flag)
            if value is None and param.default is not inspect.Parameter.empty:
                value = param.default
            elif (not value and param.default not in (inspect.Parameter.empty,
                                                      None, 0, "", False)):
                value = param.default
            if param.annotation in (bool, "bool") and value is not None:
                value = bool(value)
            kwargs[param.name] = value
        return func(repo, **kwargs)

    return handler




def _player_eligibility(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=a["player_id"], team_id=a["team_id"],
        on=parse_date(a["on"], field="on"),
    )
    return {"eligible": not reasons, "reasons": reasons}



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
    "player_register": bind("player_register", domain_eligibility.register_player),
    "registration_decide": bind("registration_decide", domain_eligibility.decide_registration),
    "registration_release": bind("registration_release", domain_eligibility.release_player),
    "player_eligibility": _player_eligibility,
    "team_squad": bind("team_squad", domain_eligibility.squad),
    "team_roster_status": bind("team_roster_status", domain_eligibility.roster_status),
    "fixture_schedule": bind("fixture_schedule", domain_scheduling.schedule_fixture),
    "fixture_conflicts": _fixture_conflicts,
    "division_round_robin": bind("division_round_robin", domain_scheduling.generate_round_robin),
    "fixture_postpone": bind("fixture_postpone", domain_scheduling.postpone_fixture),
    "fixture_reschedule": bind("fixture_reschedule", domain_scheduling.reschedule_fixture),
    "fixture_cancel": bind("fixture_cancel", domain_scheduling.cancel_fixture),
    "result_record": bind("result_record", domain_results.record_result),
    "event_record": bind("event_record", domain_results.record_event),
    "result_verify": bind("result_verify", domain_results.verify_result),
    "result_dispute": bind("result_dispute", domain_results.dispute_result),
    "result_void": bind("result_void", domain_results.void_result),
    "fixture_forfeit": bind("fixture_forfeit", domain_results.forfeit_fixture),
    "fixture_abandon": bind("fixture_abandon", domain_results.abandon_fixture),
    "standings": bind("standings", domain_standings.standings),
    "team_form": bind("team_form", domain_standings.team_form),
    "case_report": bind("case_report", domain_discipline.report_case),
    "case_charge": bind("case_charge", domain_discipline.charge_case),
    "case_decide": bind("case_decide", domain_discipline.decide_case),
    "case_dismiss": bind("case_dismiss", domain_discipline.dismiss_case),
    "case_card_totals": bind("case_card_totals", domain_discipline.card_totals),
    "appeal_lodge": bind("appeal_lodge", domain_discipline.lodge_appeal),
    "appeal_decide": bind("appeal_decide", domain_discipline.decide_appeal),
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
