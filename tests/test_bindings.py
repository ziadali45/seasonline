"""Declarative handler bindings audited against the verb registry."""

from __future__ import annotations

import inspect

from seasonline.cli_handlers import _BOUND_TABLE, _SPECIAL_HANDLERS, BOUND, HANDLERS, bind
from seasonline.cli_registry import ADMIN_VERBS, DOMAIN_VERBS
from tests.factories import ACTOR, AT

ALIASES = {"amount_cents": "amount", "base_fee_cents": "base_fee",
           "cost_cents": "cost", "fee_cents": "fee",
           "fine_cents": "fine", "unit_cents": "unit"}


def test_every_bound_parameter_is_a_declared_flag() -> None:
    verbs = {verb.handler: verb
             for verb in DOMAIN_VERBS + ADMIN_VERBS if verb.handler}
    for name, func in BOUND.items():
        flags = {arg.name for arg in verbs[name].args}
        params = [p for p in inspect.signature(func).parameters.values()
                  if p.name not in ("repo", "actor", "at")]
        for param in params:
            flag = ALIASES.get(param.name, param.name)
            assert flag in flags or param.default is not inspect.Parameter.empty, (
                name, param.name)
        covered = {ALIASES.get(p.name, p.name) for p in params}
        assert flags <= covered, (name, flags - covered)


def test_bound_handlers_cover_domain_verbs() -> None:
    # Hand-written handlers: result-wrapping domain verbs plus the
    # admin/portability verbs dispatched outside the binding table.
    special = {"player_eligibility", "fixture_conflicts", "suspension_refresh",
               "player_banned", "party_refund", "integrity_check",
               "integrity_reconcile",
               "report_run", "report_list", "audit_list", "audit_segment",
               "audit_verify", "backup", "backup_restore_proof",
               "backup_verify", "bundle_compare", "bundle_dry_run",
               "bundle_manifest", "bundle_plan", "bundle_validate",
               "commands", "export", "health", "import", "init",
               "integrity_proof", "metrics_serve", "restore",
               "season_export", "season_verify_bundle", "seed_demo"}
    declared = {verb.handler for verb in DOMAIN_VERBS + ADMIN_VERBS
                if verb.handler}
    assert declared == set(BOUND) | special
    assert set(BOUND) <= set(HANDLERS)


def test_bind_alias_defaults_and_falsy_fallback() -> None:
    seen: dict[str, object] = {}

    def fake(repo: object, *, fine_cents: int = 0, pitch: int = 1,
             warn_days: int = 30, approve: bool = True,
             actor: str = "", at: str = "") -> dict[str, object]:
        seen.update(fine_cents=fine_cents, pitch=pitch, warn_days=warn_days,
                    approve=approve, actor=actor, at=at)
        return seen

    handler = bind("fake_probe", fake)
    result = handler(None, {"fine": 250, "pitch": 0, "warn_days": 0,
                                "approve": 0}, "sec", "2026-09-01T00:00:00Z")
    assert result == {"fine_cents": 250, "pitch": 1, "warn_days": 0,
                      "approve": False, "actor": "sec",
                      "at": "2026-09-01T00:00:00Z"}
    del BOUND["fake_probe"]


def test_bound_table_keys_are_unique_and_disjoint_from_special() -> None:
    table_keys = [name for name, _func in _BOUND_TABLE]
    assert len(table_keys) == 162  # bound census
    assert len(set(table_keys)) == len(table_keys)
    assert not set(table_keys) & set(_SPECIAL_HANDLERS)
    assert len(_SPECIAL_HANDLERS) == 22
    assert len(HANDLERS) == len(table_keys) + len(_SPECIAL_HANDLERS)
    assert set(BOUND) == set(table_keys)


def test_bound_table_functions_are_the_registered_ones() -> None:
    from seasonline import domain_fees, domain_playoffs, fees_closeout
    by_key = dict(_BOUND_TABLE)
    assert by_key["invoice_create"] is domain_fees.create_invoice
    assert by_key["bracket_create"] is domain_playoffs.create_bracket
    assert by_key["season_fees"] is fees_closeout.season_fees_closeout
    assert all(callable(func) for _name, func in _BOUND_TABLE)
    modules = {func.__module__ for _name, func in _BOUND_TABLE}
    assert "seasonline.domain_sheets" in modules
    assert "seasonline.fees_waterfall" in modules


def test_special_handlers_keep_result_wrapping_shapes() -> None:
    expected_special = {
        "audit_segment", "backup_restore_proof", "backup_verify",
        "bundle_compare", "bundle_dry_run", "bundle_manifest",
        "bundle_plan", "bundle_validate", "export", "fixture_conflicts",
        "import", "integrity_check", "integrity_proof",
        "integrity_reconcile", "party_refund", "player_banned", "player_eligibility",
        "report_list", "report_run", "season_export",
        "season_verify_bundle", "suspension_refresh",
    }
    assert set(_SPECIAL_HANDLERS) == expected_special
    for name in expected_special:
        assert HANDLERS[name] is _SPECIAL_HANDLERS[name]


def test_bound_handler_dispatches_through_table(repo, setup) -> None:
    handler = HANDLERS["standings"]
    table_args = {"division_id": int(setup["division"]["id"]), "as_of": "2026-09-05"}
    rows = handler(repo, table_args, ACTOR, AT)
    assert [row["team"] for row in rows] == ["Alpha", "Beta"]
    assert [row["points"] for row in rows] == [0, 0]
    assert [row["played"] for row in rows] == [0, 0]


def test_bound_handler_injects_actor_and_at(repo, setup) -> None:
    handler = HANDLERS["season_timeline"]
    timeline = handler(repo, {"season_id": int(setup["season"]["id"])}, ACTOR, AT)
    assert timeline["season_id"] == int(setup["season"]["id"])
    assert timeline["phase"] == "play"
    assert timeline["events"][0]["actor"] == ACTOR
    fees_args = {"season_id": int(setup["season"]["id"]), "as_of": "2026-09-05"}
    fees = HANDLERS["season_fees"](repo, fees_args, ACTOR, AT)
    assert fees["season_id"] == int(setup["season"]["id"])
    assert fees["fees_settled"] is True
    assert fees["blockers"] == []


def test_every_handler_key_is_a_declared_verb_handler() -> None:
    declared_handlers = {verb.handler for verb in DOMAIN_VERBS + ADMIN_VERBS if verb.handler}
    assert set(HANDLERS) <= declared_handlers
    unhandled = declared_handlers - set(HANDLERS)
    assert unhandled == {
        "audit_list", "audit_verify", "backup", "commands", "health",
        "init", "metrics_serve", "restore", "seed_demo",
    }


def test_bound_table_covers_each_domain_area() -> None:
    keys = {name for name, _func in _BOUND_TABLE}
    for prefix in ("player_", "fixture_", "result_", "case_", "invoice_",
                   "payment_", "official_", "bracket_", "team_sheet_",
                   "season_", "division_", "fees_", "award_", "kit_"):
        assert any(key.startswith(prefix) for key in keys), prefix
    assert "team_sheet_submit" in keys
    assert "fixture_substitution" in keys
    assert "result_confirmation" in keys
    assert "payment_waterfall" in keys
    assert "bracket_award" in keys


def test_bound_functions_keep_domain_module_identity() -> None:
    by_key = {name: func for name, func in _BOUND_TABLE}
    assert by_key["standings"].__module__ == "seasonline.domain_standings"
    assert by_key["arrears"].__module__ == "seasonline.domain_payments"
    assert by_key["fees_ageing"].__module__ == "seasonline.fees_ageing"
    assert by_key["bracket_tie"].__module__ == "seasonline.playoff_ties"
    assert by_key["team_sheet_lock"].__module__ == "seasonline.domain_sheets"
    assert by_key["invoice_void"].__module__ == "seasonline.domain_payments"
    assert by_key["case_tariff"].__module__ == "seasonline.engine_adapters"
    assert by_key["audit_trail"].__module__ == "seasonline.audit_views"


def test_read_only_bound_handlers_dispatch_on_setup(repo, setup) -> None:
    setup_season_id = int(setup["season"]["id"])
    division_id = int(setup["division"]["id"])
    squad = HANDLERS["team_squad"](
        repo, {"team_id": int(setup["teams"][0]["id"]),
               "season_id": setup_season_id}, ACTOR, AT)
    assert squad == []  # no registrations in the bare setup
    outcome_args = {"division_id": division_id, "as_of": "2026-09-05"}
    outcomes = HANDLERS["division_outcomes"](repo, outcome_args, ACTOR, AT)
    assert outcomes["division_id"] == division_id
    rollup = HANDLERS["fees_rollup"](
        repo, {"season_id": setup_season_id, "as_of": "2026-09-05"}, ACTOR, AT)
    assert rollup["season_id"] == setup_season_id
    arrears_rows = HANDLERS["arrears"](
        repo, {"as_of": "2026-09-05"}, ACTOR, AT)
    assert arrears_rows == []
