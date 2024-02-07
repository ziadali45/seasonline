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
    analytics_operations,
    audit_views,
    backup_views,
    bundle_views,
    discipline_process,
    discipline_views,
    domain_bookings,
    domain_calendar,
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
    domain_season,
    domain_sheets,
    domain_standings,
    domain_workflows,
    eligibility_audit,
    eligibility_views,
    engine_adapters,
    fees_ageing,
    fees_closeout,
    fees_escalation,
    fees_joining,
    fees_late,
    fees_plans,
    fees_refunds,
    fees_rollup,
    fees_waterfall,
    integrity_proofs,
    playoff_awards,
    playoff_eligibility,
    playoff_scheduling,
    playoff_summary,
    playoff_ties,
    portability,
    reconciliation,
    reports,
    season_analytics,
    season_bundle,
    table_audit,
    table_views,
)
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

Handler = Callable[[Repository, dict[str, Any], str, str], Any]

# CLI flag name for a domain parameter when the two differ (money flags are
# short at the edge, explicit cents in the domain).
_ARG_ALIASES = {"amount_cents": "amount", "base_fee_cents": "base_fee",
                "cost_cents": "cost",
                "fee_cents": "fee", "fine_cents": "fine", "unit_cents": "unit"}

# Domain functions bound declaratively below; tests audit every binding
# against the verb registry so a renamed flag cannot silently mis-bind.
BOUND: dict[str, Callable[..., Any]] = {}
_KEEP_FALSY = {"warn_days"}  # 0 is a real warning horizon, not "unset"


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
            empty = inspect.Parameter.empty
            if (value is None and param.default is not empty) or (
                    not value and param.name not in _KEEP_FALSY
                    and param.annotation not in (bool, "bool")
                    and param.default not in (empty, None, 0, "", False)):
                value = param.default
            if param.annotation in (bool, "bool") and value is not None:
                value = bool(value)
            kwargs[param.name] = value
        return func(repo, **kwargs)

    return handler




def _player_eligibility(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    findings = domain_eligibility.eligibility_findings(
        repo, player_id=a["player_id"], team_id=a["team_id"],
        on=parse_date(a["on"], field="on"),
    )
    return {"eligible": not findings,
            "codes": [finding["code"] for finding in findings],
            "reasons": [finding["message"] for finding in findings],
            "findings": findings}



def _fixture_conflicts(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=a["division_id"], home_team_id=a["home_team_id"],
        away_team_id=a["away_team_id"], venue_id=a.get("venue_id"),
        pitch=a.get("pitch") or 1, scheduled_on=a["scheduled_on"],
        kickoff_at=a["kickoff_at"],
        min_rest_hours=a.get("min_rest_hours") or 0,
        allow_double_header=bool(a.get("allow_double_header")),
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


def _guarded(produce: Callable[..., Any], verdict: str, code: str,
             detail: Callable[[dict[str, Any], dict[str, Any]], str],
             *, refuse_when: bool = False) -> Handler:
    """Handler for report verbs that refuse on a negative verdict.

    ``produce(repo, args, actor, at)`` returns the report dict; the verb
    refuses with ``code`` when ``report[verdict]`` is falsy (or truthy
    with ``refuse_when``, for partial-import outcomes), spelling the
    refusal from the report via ``detail``.  One home for the
    produce-check-refuse shape the bundle, backup, audit-segment and
    integrity-proof verbs share, so exit behaviour cannot drift per verb.
    """
    def handler(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
        report = produce(repo, a, actor, at)
        failed = bool(report[verdict]) is refuse_when
        if failed:
            raise RefusalError(code, detail(a, report))
        return report

    return handler


def _path_only(func: Callable[..., Any]) -> Handler:
    """Adapt a ``func(Path)`` view (no repository) to a handler."""
    return lambda repo, a, actor, at: func(Path(a["path"]))


def _repo_path(func: Callable[..., Any]) -> Handler:
    """Adapt a ``func(repo, Path)`` view to a handler."""
    return lambda repo, a, actor, at: func(repo, Path(a["path"]))


def _suspension_refresh(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    completed = domain_discipline.refresh_suspensions(repo, as_of=a["as_of"], actor=actor, at=at)
    return {"completed": completed}


def _player_banned(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    suspension = domain_discipline.player_banned_on(repo, a["player_id"], on=a["on"])
    return {"banned": suspension is not None, "suspension": suspension}


def _integrity_reconcile(repo: Repository, a: dict[str, Any], actor: str,
                         at: str) -> Any:
    if a.get("repair"):
        return reconciliation.repair_derived(repo, actor=actor, at=at)
    return reconciliation.drift_summary(repo)


def _report_list(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return [{"report": report.name, "description": report.description,
             "params": ", ".join(report.params)} for report in reports.REPORTS]


HANDLERS: dict[str, Handler] = {
    "player_register": bind("player_register", domain_eligibility.register_player),
    "registration_decide": bind("registration_decide", domain_eligibility.decide_registration),
    "registration_release": bind("registration_release", domain_eligibility.release_player),
    "player_eligibility": _player_eligibility,
    "team_squad": bind("team_squad", domain_eligibility.squad),
    "team_roster_status": bind("team_roster_status", domain_eligibility.roster_status),
    "season_phase": bind("season_phase", domain_season.season_phase),
    "season_advance": bind("season_advance", domain_season.advance_season),
    "season_archive": bind("season_archive", domain_season.archive_season),
    "season_timeline": bind("season_timeline", domain_season.season_timeline),
    "season_fees": bind("season_fees", fees_closeout.season_fees_closeout),
    "fixture_schedule": bind("fixture_schedule", domain_scheduling.schedule_fixture),
    "fixture_conflicts": _fixture_conflicts,
    "division_round_robin": bind("division_round_robin", domain_calendar.generate_round_robin),
    "division_calendar_plan": bind("division_calendar_plan",
                                   domain_calendar.calendar_plan),
    "fixture_postpone": bind("fixture_postpone", domain_scheduling.postpone_fixture),
    "fixture_reschedule": bind("fixture_reschedule", domain_scheduling.reschedule_fixture),
    "fixture_reschedule_plan": bind("fixture_reschedule_plan",
                                    domain_scheduling.reschedule_plan),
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
    "case_tariff": bind("case_tariff", engine_adapters.case_tariff),
    "appeal_lodge": bind("appeal_lodge", domain_discipline.lodge_appeal),
    "appeal_decide": bind("appeal_decide", domain_discipline.decide_appeal),
    "suspension_refresh": _suspension_refresh,
    "player_banned": _player_banned,
    "invoice_create": bind("invoice_create", domain_fees.create_invoice),
    "invoice_add_line": bind("invoice_add_line", domain_fees.add_invoice_line),
    "invoice_issue": bind("invoice_issue", domain_fees.issue_invoice),
    "invoice_instalment_plan": bind("invoice_instalment_plan",
                                    engine_adapters.invoice_instalment_plan),
    "invoice_plan_status": bind("invoice_plan_status", fees_plans.plan_status),
    "invoice_plan_reschedule": bind("invoice_plan_reschedule", fees_plans.reschedule_plan),
    "fees_generate": bind("fees_generate", domain_fees.generate_team_fees),
    "payment_record": bind("payment_record", domain_payments.record_payment),
    "payment_waterfall": bind("payment_waterfall", fees_waterfall.payment_waterfall),
    "payment_allocate": bind("payment_allocate", domain_payments.allocate_payment),
    "payment_reverse": bind("payment_reverse", domain_payments.reverse_payment),
    "credit_issue": bind("credit_issue", domain_payments.issue_credit_note),
    "invoice_void": bind("invoice_void", domain_payments.void_invoice),
    "invoice_refund": bind("invoice_refund", fees_refunds.refund_withdrawal),
    "fees_late": bind("fees_late", domain_payments.apply_late_fees),
    "fees_late_tiered": bind("fees_late_tiered", fees_late.apply_tiered_late_fees),
    "arrears": bind("arrears", domain_payments.arrears),
    "fees_ageing": bind("fees_ageing", fees_ageing.fees_ageing),
    "fees_escalation": bind("fees_escalation", fees_escalation.escalation_report),
    "official_assign": bind("official_assign", domain_officials.assign_official),
    "official_eligibility": bind("official_eligibility",
                                 domain_officials.official_eligibility),
    "fixture_officials_plan": bind("fixture_officials_plan",
                                   domain_officials.officials_plan),
    "assignment_respond": bind("assignment_respond", domain_officials.respond_assignment),
    "assignment_complete": bind("assignment_complete", domain_officials.complete_assignment),
    "official_unassigned": bind("official_unassigned", domain_officials.unassigned_fixtures),
    "bracket_create": bind("bracket_create", domain_playoffs.create_bracket),
    "bracket_seed": bind("bracket_seed", domain_playoffs.seed_bracket),
    "bracket_winner": bind("bracket_winner", domain_playoffs.record_slot_winner),
    "bracket_tie": bind("bracket_tie", playoff_ties.record_tie),
    "bracket_schedule": bind("bracket_schedule", playoff_scheduling.schedule_slot),
    "bracket_eligibility": bind("bracket_eligibility", playoff_eligibility.bracket_eligibility),
    "bracket_award": bind("bracket_award", playoff_awards.record_champion_award),
    "bracket_summary": bind("bracket_summary", playoff_summary.bracket_summary),
    "bracket_show": bind("bracket_show", domain_playoffs.bracket_view),
    "bracket_aggregate": bind("bracket_aggregate",
                              engine_adapters.bracket_aggregate),
    "communication_send": bind("communication_send", domain_operations.send_communication),
    "transfer_request": bind("transfer_request", domain_operations.request_transfer),
    "transfer_decide": bind("transfer_decide", domain_operations.decide_transfer),
    "waitlist_offer": bind("waitlist_offer", domain_operations.offer_waitlist_place),
    "waitlist_respond": bind("waitlist_respond", domain_operations.respond_waitlist_offer),
    "venue_availability": bind("venue_availability",
                               domain_bookings.venue_availability),
    "booking_request": bind("booking_request", domain_bookings.request_booking),
    "booking_confirm": bind("booking_confirm", domain_bookings.confirm_booking),
    "booking_cancel": bind("booking_cancel", domain_bookings.cancel_booking),
    "document_refresh": bind("document_refresh", domain_compliance.refresh_documents),
    "clearance_record": bind("clearance_record", domain_compliance.record_clearance),
    "clearance_missing": bind("clearance_missing", domain_compliance.players_without_clearance),
    "clearance_revoke": bind("clearance_revoke", domain_compliance.revoke_clearance),
    "award_shortlist": bind("award_shortlist", domain_workflows.shortlist_award),
    "award_decide": bind("award_decide", domain_workflows.decide_award),
    "kit_issue": bind("kit_issue", domain_workflows.issue_kit),
    "kit_return": bind("kit_return", domain_workflows.return_kit),
    "incident_report": bind("incident_report", domain_matchday.report_incident),
    "incident_resolve": bind("incident_resolve", domain_workflows.resolve_incident),
    "team_sheet_submit": bind("team_sheet_submit", domain_sheets.submit_team_sheet),
    "team_sheet_lock": bind("team_sheet_lock", domain_sheets.lock_team_sheet),
    "team_sheet_withdraw": bind("team_sheet_withdraw",
                                domain_sheets.withdraw_team_sheet),
    "fixture_lineup_check": bind("fixture_lineup_check",
                                 domain_sheets.lineup_check),
    "fixture_substitution": bind("fixture_substitution",
                                 domain_sheets.record_substitution),
    "result_correct": bind("result_correct", domain_results.correct_result),
    "result_confirmation": bind("result_confirmation",
                                domain_results.result_confirmation),
    "task_complete": bind("task_complete", domain_workflows.complete_task),
    "task_overdue": bind("task_overdue", domain_workflows.overdue_tasks),
    "fixture_readiness": bind("fixture_readiness", domain_matchday.fixture_readiness),
    "fixture_confirm": bind("fixture_confirm", domain_matchday.confirm_fixture),
    "fees_generate_players": bind("fees_generate_players", domain_fees.generate_player_fees),
    "fees_prorate": bind("fees_prorate", fees_joining.prorate_join_fee),
    "division_outcomes": bind("division_outcomes", domain_standings.season_outcomes),
    "division_projection": bind("division_projection",
                                engine_adapters.division_projection),
    "official_statement": bind("official_statement", domain_officials.official_statement),
    "team_statement": bind("team_statement", domain_payments.team_statement),
    "fees_rollup": bind("fees_rollup", fees_rollup.season_fee_rollup),
    "team_analytics": bind("team_analytics", season_analytics.team_season_summary),
    "player_analytics": bind("player_analytics", season_analytics.player_season_summary),
    "division_analytics": bind("division_analytics",
                               analytics_operations.division_season_summary),
    "venue_analytics": bind("venue_analytics", analytics_operations.venue_season_summary),
    "league_health": bind("league_health", analytics_operations.league_health),
    "integrity_reconcile": _integrity_reconcile,
    "integrity_check": _integrity,
    "division_tied_groups": bind("division_tied_groups",
                                 table_views.division_tied_groups),
    "team_form_splits": bind("team_form_splits", table_views.team_form_splits),
    "division_table_audit": bind("division_table_audit",
                                 table_audit.division_table_audit),
    "result_impact": bind("result_impact", table_audit.result_impact),
    "player_age_band": bind("player_age_band",
                            eligibility_views.player_age_band),
    "season_registration_window": bind("season_registration_window",
                                       eligibility_audit.season_registration_window),
    "division_waitlist_order": bind("division_waitlist_order",
                                    eligibility_audit.division_waitlist_order),
    "team_squad_readiness": bind("team_squad_readiness",
                                 eligibility_views.team_squad_readiness),
    "player_transfer_check": bind("player_transfer_check",
                                  eligibility_views.player_transfer_check),
    "registration_audit": bind("registration_audit",
                               eligibility_audit.division_registration_audit),
    "player_suspension_scope": bind("player_suspension_scope",
                                    discipline_views.player_suspension_scope),
    "case_sanction_preview": bind("case_sanction_preview",
                                  discipline_views.case_sanction_preview),
    "player_card_accumulation": bind("player_card_accumulation",
                                     discipline_views.player_card_accumulation),
    "case_appeal_window": bind("case_appeal_window",
                               discipline_process.case_appeal_window),
    "case_hearing_board": bind("case_hearing_board",
                               discipline_process.case_hearing_board),
    "report_run": _report_run,
    "report_list": _report_list,
    "bundle_validate": _guarded(
        lambda repo, a, actor, at: bundle_views.validate_bundle_file(repo, Path(a["path"])),
        "ok", "bundle_invalid",
        lambda a, r: f"bundle has {r['problem_count']} problem(s) "
        f"{sorted({str(p['code']) for p in r['problems']})}: {r['problems'][:10]}"),
    "bundle_plan": _repo_path(bundle_views.plan_bundle_file),
    "bundle_manifest": _path_only(bundle_views.manifest_bundle_file),
    "bundle_page": bind("bundle_page", bundle_views.export_page),
    "bundle_dry_run": _guarded(
        lambda repo, a, actor, at: bundle_views.dry_run_bundle_file(
            repo, Path(a["path"]), actor=actor, at=at),
        "partial", "import_partial",
        lambda a, r: f"dry run would import partially, retry {r['retry']}: {r['failures']}",
        refuse_when=True),
    "backup_verify": _guarded(
        lambda repo, a, actor, at: backup_views.inspect_backup(Path(a["path"])),
        "ok", "backup_invalid",
        lambda a, r: f"backup fails {r['failed_legs']}: {r}"),
    "backup_restore_proof": _guarded(
        lambda repo, a, actor, at: backup_views.restore_proof(repo, Path(a["path"])),
        "backup_ok", "backup_invalid",
        lambda a, r: f"backup fails {r['failed_legs']}; restore would be unsafe"),
    "audit_trail": bind("audit_trail", audit_views.audit_trail),
    "audit_segment": _guarded(
        lambda repo, a, actor, at: audit_views.audit_segment(
            repo, from_id=a["from_id"], to_id=a["to_id"]),
        "ok", "audit_segment_broken",
        lambda a, r: f"segment {a['from_id']}..{a['to_id']} missing "
        f"{r['missing_ids']} broken {r['broken']}"),
    "audit_entity": bind("audit_entity", audit_views.audit_entity),
    "integrity_proof": _guarded(
        lambda repo, a, actor, at: integrity_proofs.check_proof(repo, check=a.get("check")),
        "clean", "integrity_violations",
        lambda a, r: f"{r['violations']} violation(s) in {r['failing']}"),
    "integrity_repair_proof": bind("integrity_repair_proof", integrity_proofs.repair_proof),
    "season_export": lambda repo, a, actor, at: season_bundle.write_season_bundle(
        repo, int(a["season_id"]), Path(a["path"]), exported_at=at),
    "season_verify_bundle": _guarded(
        lambda repo, a, actor, at: season_bundle.verify_season_bundle(
            repo, int(a["season_id"]), Path(a["path"])),
        "ok", "season_bundle_mismatch",
        lambda a, r: f"scope_ok={r['scope_ok']} validation_ok={r['validation_ok']} "
        f"missing={r['missing']} extra={r['extra']}"),
    "bundle_compare": lambda repo, a, actor, at: bundle_views.compare_bundle_files(
        Path(a["left"]), Path(a["right"])),
    "export": lambda repo, a, actor, at: portability.write_bundle(
        repo, Path(a["path"]), exported_at=at),
    "import": _guarded(
        lambda repo, a, actor, at: portability.import_bundle(
            repo, portability.read_bundle(Path(a["path"])), actor=actor, at=at),
        "partial", "import_partial",
        lambda a, r: f"imported with {len(r['failures'])} failed row(s): {r['failures']}",
        refuse_when=True),}
