"""Declarative handler bindings audited against the verb registry."""

from __future__ import annotations

import inspect

from seasonline.cli_handlers import BOUND, HANDLERS, bind
from seasonline.cli_registry import ADMIN_VERBS, DOMAIN_VERBS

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
               "player_banned", "integrity_check", "integrity_reconcile",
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
