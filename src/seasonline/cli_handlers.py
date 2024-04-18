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
    communications_trail,
    discipline_followthrough,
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
    eligibility_followthrough,
    eligibility_reporting,
    eligibility_views,
    engine_adapters,
    fees_ageing,
    fees_closeout,
    fees_escalation,
    fees_joining,
    fees_late,
    fees_plans,
    fees_refunds,
    fees_reporting,
    fees_rollup,
    fees_waterfall,
    integrity_proofs,
    matchday_reporting,
    playoff_awards,
    playoff_ceremony,
    playoff_eligibility,
    playoff_scheduling,
    playoff_summary,
    playoff_ties,
    portability,
    reconciliation,
    refund_party,
    reports,
    scheduling_cascade,
    scheduling_followthrough,
    season_analytics,
    season_bundle,
    season_milestones,
    season_reporting,
    settlement_plan,
    table_audit,
    table_views,
    writeoff_workflow,
)
from seasonline.errors import InputError, RefusalError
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

    def bound_handler(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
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

    return bound_handler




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
    def guarded_handler(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
        report = produce(repo, a, actor, at)
        failed = bool(report[verdict]) is refuse_when
        if failed:
            raise RefusalError(code, detail(a, report))
        return report

    return guarded_handler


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


def _party_refund(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    """Party refund write, or its preview with ``--preview``.

    The preview needs no date or reason because it writes nothing;
    the write refuses without both rather than inventing either.
    """
    if a.get("preview"):
        return refund_party.refund_preview(
            repo, amount_cents=a["amount"], team_id=a.get("team_id"),
            player_id=a.get("player_id"))
    if not a.get("refunded_on") or not a.get("reason"):
        raise InputError("refund_fields",
                         "party refund needs --refunded-on and --reason")
    return refund_party.refund_party(
        repo, amount_cents=a["amount"], refunded_on=a["refunded_on"],
        reason=a["reason"], actor=actor, at=at,
        team_id=a.get("team_id"), player_id=a.get("player_id"))


def _report_list(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return [{"report": report.name, "description": report.description,
             "params": ", ".join(report.params)} for report in reports.REPORTS]


# Bound verbs declared once as (handler key, domain function) rows; the
# key is spelled once, so a renamed verb cannot bind under a stale key
# in one place and dispatch under another.  Hand-written handlers below
# keep the result-wrapping shapes a plain binding cannot express.
_BOUND_TABLE: tuple[tuple[str, Callable[..., Any]], ...] = (
    ("player_register", domain_eligibility.register_player),
    ("registration_decide", domain_eligibility.decide_registration),
    ("registration_release", domain_eligibility.release_player),
    ("registration_reinstate",
     eligibility_followthrough.reinstate_registration),
    ("team_squad", domain_eligibility.squad),
    ("team_roster_status", domain_eligibility.roster_status),
    ("season_phase", domain_season.season_phase),
    ("season_advance", domain_season.advance_season),
    ("season_archive", domain_season.archive_season),
    ("season_timeline", domain_season.season_timeline),
    ("season_fees", fees_closeout.season_fees_closeout),
    ("season_pace", season_reporting.season_pace),
    ("division_forecast", season_reporting.division_forecast),
    ("season_milestones", season_milestones.season_milestones),
    ("matchday_board", matchday_reporting.matchday_board),
    ("matchday_scoring", matchday_reporting.matchday_scoring),
    ("fees_collection", fees_reporting.season_collection),
    ("fees_concentration", fees_reporting.season_payer_concentration),
    ("fees_due_horizon", fees_reporting.season_due_horizon),
    ("season_expiry_horizon", eligibility_reporting.season_expiry_horizon),
    ("division_census", eligibility_reporting.division_census),
    ("team_workload", matchday_reporting.team_workload),
    ("fixture_schedule", domain_scheduling.schedule_fixture),
    ("division_round_robin", domain_calendar.generate_round_robin),
    ("fixture_postpone", domain_scheduling.postpone_fixture),
    ("fixture_reschedule", domain_scheduling.reschedule_fixture),
    ("fixture_cancel", domain_scheduling.cancel_fixture),
    ("result_record", domain_results.record_result),
    ("event_record", domain_results.record_event),
    ("result_verify", domain_results.verify_result),
    ("result_dispute", domain_results.dispute_result),
    ("result_void", domain_results.void_result),
    ("fixture_forfeit", domain_results.forfeit_fixture),
    ("fixture_abandon", domain_results.abandon_fixture),
    ("standings", domain_standings.standings),
    ("team_form", domain_standings.team_form),
    ("case_report", domain_discipline.report_case),
    ("case_charge", domain_discipline.charge_case),
    ("case_decide", domain_discipline.decide_case),
    ("case_dismiss", domain_discipline.dismiss_case),
    ("case_card_totals", domain_discipline.card_totals),
    ("case_tariff", engine_adapters.case_tariff),
    ("appeal_lodge", domain_discipline.lodge_appeal),
    ("appeal_decide", domain_discipline.decide_appeal),
    ("invoice_create", domain_fees.create_invoice),
    ("invoice_add_line", domain_fees.add_invoice_line),
    ("invoice_issue", domain_fees.issue_invoice),
    ("invoice_plan_status", fees_plans.plan_status),
    ("invoice_plan_reschedule", fees_plans.reschedule_plan),
    ("fees_generate", domain_fees.generate_team_fees),
    ("payment_record", domain_payments.record_payment),
    ("payment_waterfall", fees_waterfall.payment_waterfall),
    ("payment_allocate", domain_payments.allocate_payment),
    ("payment_reverse", domain_payments.reverse_payment),
    ("credit_issue", domain_payments.issue_credit_note),
    ("invoice_void", domain_payments.void_invoice),
    ("invoice_refund", fees_refunds.refund_withdrawal),
    ("fees_late", domain_payments.apply_late_fees),
    ("fees_late_tiered", fees_late.apply_tiered_late_fees),
    ("arrears", domain_payments.arrears),
    ("fees_ageing", fees_ageing.fees_ageing),
    ("fees_escalation", fees_escalation.escalation_report),
    ("invoice_write_off_request", writeoff_workflow.request_write_off),
    ("write_off_decide", writeoff_workflow.decide_write_off),
    ("fees_settlement_plan", settlement_plan.arrears_settlement_plan),
    ("write_off_queue", writeoff_workflow.write_off_queue),
    ("official_assign", domain_officials.assign_official),
    ("assignment_respond", domain_officials.respond_assignment),
    ("assignment_complete", domain_officials.complete_assignment),
    ("official_unassigned", domain_officials.unassigned_fixtures),
    ("bracket_create", domain_playoffs.create_bracket),
    ("bracket_seed", domain_playoffs.seed_bracket),
    ("bracket_winner", domain_playoffs.record_slot_winner),
    ("bracket_tie", playoff_ties.record_tie),
    ("bracket_schedule", playoff_scheduling.schedule_slot),
    ("bracket_eligibility", playoff_eligibility.bracket_eligibility),
    ("bracket_award", playoff_awards.record_champion_award),
    ("bracket_summary", playoff_summary.bracket_summary),
    ("bracket_honours", playoff_ceremony.record_ceremony),
    ("ceremony_schedule", playoff_ceremony.schedule_ceremony),
    ("ceremony_hold", playoff_ceremony.hold_ceremony),
    ("ceremony_cancel", playoff_ceremony.cancel_ceremony),
    ("ceremony_reschedule", playoff_ceremony.reschedule_ceremony),
    ("bracket_completion", playoff_ceremony.bracket_completion),
    ("season_honours_roll", playoff_ceremony.season_honours_roll),
    ("bracket_show", domain_playoffs.bracket_view),
    ("communication_send", domain_operations.send_communication),
    ("communication_trail", communications_trail.communication_trail),
    ("transfer_request", domain_operations.request_transfer),
    ("transfer_decide", domain_operations.decide_transfer),
    ("waitlist_offer", domain_operations.offer_waitlist_place),
    ("waitlist_respond", domain_operations.respond_waitlist_offer),
    ("booking_request", domain_bookings.request_booking),
    ("booking_confirm", domain_bookings.confirm_booking),
    ("booking_cancel", domain_bookings.cancel_booking),
    ("document_refresh", domain_compliance.refresh_documents),
    ("clearance_record", domain_compliance.record_clearance),
    ("clearance_missing", domain_compliance.players_without_clearance),
    ("clearance_expiry_sweep", eligibility_followthrough.expire_clearances),
    ("clearance_revoke", domain_compliance.revoke_clearance),
    ("award_shortlist", domain_workflows.shortlist_award),
    ("award_decide", domain_workflows.decide_award),
    ("kit_issue", domain_workflows.issue_kit),
    ("kit_return", domain_workflows.return_kit),
    ("incident_report", domain_matchday.report_incident),
    ("incident_resolve", domain_workflows.resolve_incident),
    ("team_sheet_submit", domain_sheets.submit_team_sheet),
    ("team_sheet_lock", domain_sheets.lock_team_sheet),
    ("result_correct", domain_results.correct_result),
    ("task_complete", domain_workflows.complete_task),
    ("task_overdue", domain_workflows.overdue_tasks),
    ("fixture_readiness", domain_matchday.fixture_readiness),
    ("fixture_confirm", domain_matchday.confirm_fixture),
    ("fees_generate_players", domain_fees.generate_player_fees),
    ("fees_prorate", fees_joining.prorate_join_fee),
    ("division_outcomes", domain_standings.season_outcomes),
    ("official_statement", domain_officials.official_statement),
    ("team_statement", domain_payments.team_statement),
    ("fees_rollup", fees_rollup.season_fee_rollup),
    ("team_analytics", season_analytics.team_season_summary),
    ("player_analytics", season_analytics.player_season_summary),
    ("venue_analytics", analytics_operations.venue_season_summary),
    ("league_health", analytics_operations.league_health),
    ("team_form_splits", table_views.team_form_splits),
    ("result_impact", table_audit.result_impact),
    ("bundle_page", bundle_views.export_page),
    ("audit_trail", audit_views.audit_trail),
    ("audit_entity", audit_views.audit_entity),
    ("integrity_repair_proof", integrity_proofs.repair_proof),
    ("division_calendar_plan", domain_calendar.calendar_plan),
    ("fixture_reschedule_plan", domain_scheduling.reschedule_plan),
    ("invoice_instalment_plan", engine_adapters.invoice_instalment_plan),
    ("official_eligibility", domain_officials.official_eligibility),
    ("fixture_officials_plan", domain_officials.officials_plan),
    ("bracket_aggregate", engine_adapters.bracket_aggregate),
    ("venue_availability", domain_bookings.venue_availability),
    ("team_sheet_withdraw", domain_sheets.withdraw_team_sheet),
    ("fixture_lineup_check", domain_sheets.lineup_check),
    ("fixture_substitution", domain_sheets.record_substitution),
    ("result_confirmation", domain_results.result_confirmation),
    ("division_projection", engine_adapters.division_projection),
    ("division_analytics", analytics_operations.division_season_summary),
    ("division_tied_groups", table_views.division_tied_groups),
    ("division_table_audit", table_audit.division_table_audit),
    ("player_age_band", eligibility_views.player_age_band),
    ("season_registration_window", eligibility_audit.season_registration_window),
    ("division_waitlist_order", eligibility_audit.division_waitlist_order),
    ("team_squad_readiness", eligibility_views.team_squad_readiness),
    ("player_transfer_check", eligibility_views.player_transfer_check),
    ("registration_audit", eligibility_audit.division_registration_audit),
    ("player_suspension_scope", discipline_views.player_suspension_scope),
    ("suspension_serving", discipline_followthrough.suspension_serving),
    ("appeal_withdraw", discipline_followthrough.withdraw_appeal),
    ("venue_sharing_plan", scheduling_followthrough.venue_sharing_plan),
    ("official_travel_rest", scheduling_followthrough.official_travel_rest),
    ("fixture_cascade_rebook", scheduling_cascade.cascade_rebook),
    ("case_sanction_preview", discipline_views.case_sanction_preview),
    ("player_card_accumulation", discipline_views.player_card_accumulation),
    ("case_appeal_window", discipline_process.case_appeal_window),
    ("case_hearing_board", discipline_process.case_hearing_board),
)
_SPECIAL_HANDLERS: dict[str, Handler] = {
    "player_eligibility": _player_eligibility,
    "fixture_conflicts": _fixture_conflicts,
    "suspension_refresh": _suspension_refresh,
    "player_banned": _player_banned,
    "party_refund": _party_refund,
    "integrity_reconcile": _integrity_reconcile,
    "integrity_check": _integrity,
    "report_run": _report_run,
    "report_list": _report_list,
    "bundle_validate": _guarded(
        lambda repo, a, actor, at: bundle_views.validate_bundle_file(repo, Path(a["path"])),
        "ok", "bundle_invalid",
        lambda a, r: f"bundle has {r['problem_count']} problem(s) "
        f"{sorted({str(p['code']) for p in r['problems']})}: {r['problems'][:10]}"),
    "bundle_plan": _repo_path(bundle_views.plan_bundle_file),
    "bundle_manifest": _path_only(bundle_views.manifest_bundle_file),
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
    "audit_segment": _guarded(
        lambda repo, a, actor, at: audit_views.audit_segment(
            repo, from_id=a["from_id"], to_id=a["to_id"]),
        "ok", "audit_segment_broken",
        lambda a, r: f"segment {a['from_id']}..{a['to_id']} missing "
        f"{r['missing_ids']} broken {r['broken']}"),
    "integrity_proof": _guarded(
        lambda repo, a, actor, at: integrity_proofs.check_proof(repo, check=a.get("check")),
        "clean", "integrity_violations",
        lambda a, r: f"{r['violations']} violation(s) in {r['failing']}"),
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
        refuse_when=True)}
HANDLERS: dict[str, Handler] = {
    **{name: bind(name, func) for name, func in _BOUND_TABLE},
    **_SPECIAL_HANDLERS,
}
