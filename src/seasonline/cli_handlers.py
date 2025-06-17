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
    audit_views,
    backup_views,
    bundle_views,
    domain_discipline,
    domain_eligibility,
    domain_integrity,
    domain_scheduling,
    integrity_proofs,
    portability,
    reconciliation,
    refund_party,
    reports,
    season_bundle,
    season_rollover_adapters,
)
from seasonline.cli_bindings import BOUND_TABLE as _BOUND_TABLE
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

Handler = Callable[[Repository, dict[str, Any], str, str], Any]

# CLI flag name for a domain parameter when the two differ (money flags are
# short at the edge, explicit cents in the domain).
_ARG_ALIASES = {"amount_cents": "amount", "base_fee_cents": "base_fee",
                "cap_cents": "cap", "cost_cents": "cost", "fee_cents": "fee", "fine_cents": "fine",
                "floor_cents": "floor", "resale_fee_cents": "resale_fee",
                "senior_rate_cents": "senior_rate", "unit_cents": "unit",
                "youth_rate_cents": "youth_rate"}

# Domain functions bound declaratively below; tests audit every binding
# against the verb registry so a renamed flag cannot silently mis-bind.
BOUND: dict[str, Callable[..., Any]] = {}
_KEEP_FALSY = {"warn_days", "min_registered_players", "playoff_places",
               "promotion_places", "relegation_places", "window_days",
               "min_completed", "min_observed", "max_in_window", "min_rest_days",
               "mentee_max_grade", "min_grade_gap", "max_mentees",
               "min_observed_share_bp", "late_confirm_days", "licence_warn_days",
               "pass_score_bp", "changing_rooms", "horizon_days", "high_score",
               "medium_score"}  # 0 is a real value, judged by the domain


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
        repo, player_id=a["player_id"], team_id=a["team_id"], on=parse_date(a["on"], field="on"),
    )
    return {"eligible": not findings, "codes": [finding["code"] for finding in findings],
            "reasons": [finding["message"] for finding in findings], "findings": findings}


def _fixture_conflicts(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=a["division_id"], home_team_id=a["home_team_id"],
        away_team_id=a["away_team_id"], venue_id=a.get("venue_id"),
        pitch=a.get("pitch") or 1, scheduled_on=a["scheduled_on"], kickoff_at=a["kickoff_at"],
        min_rest_hours=a.get("min_rest_hours") or 0,
        allow_double_header=bool(a.get("allow_double_header")),)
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


def _integrity_reconcile(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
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
            repo, amount_cents=a["amount"], team_id=a.get("team_id"), player_id=a.get("player_id"))
    if not a.get("refunded_on") or not a.get("reason"):
        raise InputError("refund_fields", "party refund needs --refunded-on and --reason")
    return refund_party.refund_party(
        repo, amount_cents=a["amount"], refunded_on=a["refunded_on"],
        reason=a["reason"], actor=actor, at=at,
        team_id=a.get("team_id"), player_id=a.get("player_id"))


def _report_list(repo: Repository, a: dict[str, Any], actor: str, at: str) -> Any:
    return [{"report": report.name, "description": report.description,
             "params": ", ".join(report.params)} for report in reports.REPORTS]


_SPECIAL_HANDLERS: dict[str, Handler] = {
    "player_eligibility": _player_eligibility, "fixture_conflicts": _fixture_conflicts,
    "suspension_refresh": _suspension_refresh, "player_banned": _player_banned,
    "party_refund": _party_refund, "integrity_reconcile": _integrity_reconcile,
    "integrity_check": _integrity, "report_run": _report_run,
    "report_list": _report_list, "bundle_validate": _guarded(
        lambda repo, a, actor, at: bundle_views.validate_bundle_file(repo, Path(a["path"])),
        "ok", "bundle_invalid", lambda a, r: f"bundle has {r['problem_count']} problem(s) "
        f"{sorted({str(p['code']) for p in r['problems']})}: {r['problems'][:10]}"),
    "bundle_plan": _repo_path(bundle_views.plan_bundle_file),
    "bundle_manifest": _path_only(bundle_views.manifest_bundle_file), "bundle_dry_run": _guarded(
        lambda repo, a, actor, at: bundle_views.dry_run_bundle_file(
            repo, Path(a["path"]), actor=actor, at=at), "partial", "import_partial",
        lambda a, r: f"dry run would import partially, retry {r['retry']}: {r['failures']}",
        refuse_when=True), "backup_verify": _guarded(
        lambda repo, a, actor, at: backup_views.inspect_backup(Path(a["path"])),
        "ok", "backup_invalid", lambda a, r: f"backup fails {r['failed_legs']}: {r}"),
    "backup_restore_proof": _guarded(
        lambda repo, a, actor, at: backup_views.restore_proof(repo, Path(a["path"])),
        "backup_ok", "backup_invalid",
        lambda a, r: f"backup fails {r['failed_legs']}; restore would be unsafe"),
    "audit_segment": _guarded(
        lambda repo, a, actor, at: audit_views.audit_segment(
            repo, from_id=a["from_id"], to_id=a["to_id"]), "ok", "audit_segment_broken",
        lambda a, r: f"segment {a['from_id']}..{a['to_id']} missing "
        f"{r['missing_ids']} broken {r['broken']}"), "integrity_proof": _guarded(
        lambda repo, a, actor, at: integrity_proofs.check_proof(repo, check=a.get("check")),
        "clean", "integrity_violations",
        lambda a, r: f"{r['violations']} violation(s) in {r['failing']}"),
    "season_export": lambda repo, a, actor, at: season_bundle.write_season_bundle(
        repo, int(a["season_id"]), Path(a["path"]), exported_at=at),
    "season_verify_bundle": _guarded(
        lambda repo, a, actor, at: season_bundle.verify_season_bundle(
            repo, int(a["season_id"]), Path(a["path"])), "ok", "season_bundle_mismatch",
        lambda a, r: f"scope_ok={r['scope_ok']} validation_ok={r['validation_ok']} "
        f"missing={r['missing']} extra={r['extra']}"), "season_archive_audit": _guarded(
        lambda repo, a, actor, at: season_rollover_adapters.season_archive_audit(
            repo, int(a["season_id"]), Path(a["path"])), "complete", "archive_incomplete",
        lambda a, r: f"completeness={r['completeness_basis_points']}bp "
        f"problems={r['problem_entities']} "
        f"claimed_season={r['claimed_season_id']}"),
    "bundle_compare": lambda repo, a, actor, at: bundle_views.compare_bundle_files(
        Path(a["left"]), Path(a["right"])),
    "export": lambda repo, a, actor, at: portability.write_bundle(
        repo, Path(a["path"]), exported_at=at), "import": _guarded(
        lambda repo, a, actor, at: portability.import_bundle(
            repo, portability.read_bundle(Path(a["path"])), actor=actor, at=at),
        "partial", "import_partial",
        lambda a, r: f"imported with {len(r['failures'])} failed row(s): {r['failures']}",
        refuse_when=True)}
HANDLERS: dict[str, Handler] = {
    **{name: bind(name, func) for name, func in _BOUND_TABLE}, **_SPECIAL_HANDLERS,
}
