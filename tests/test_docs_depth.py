"""Documented standings/eligibility/discipline verbs, verified live.

The README and operations guide name these verbs; this suite proves
each documented example actually runs against the seeded demo and
that the docs cannot drift from the registry unnoticed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from seasonline.cli_registry import all_verbs
from tests.factories import SEASON_AS_OF_ARGS, catalogue_commands
from tests.factories import cli_json as _payload

ROOT = Path(__file__).resolve().parent.parent

STANDINGS_ELIGIBILITY_VERBS = ("division tied-groups", "team form-splits", "division table-audit",
    "result impact", "player age-band", "season registration-window",
    "division waitlist-order", "team squad-readiness",
    "player transfer-check", "registration audit",)

DISCIPLINE_VERBS = ("player suspension-scope", "case sanction-preview",
    "player card-accumulation", "case appeal-window", "case hearing-board",
)


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _doc_texts() -> tuple[str, str, str, str]:
    """README, operations, architecture and command index texts."""
    return (_read("README.md"), _read("docs/operations.md"),
            _read("docs/architecture.md"), _read("docs/commands.md"))


def _assert_modules(modules: tuple[str, ...], architecture: str) -> None:
    """Every module is named in the architecture guide."""
    for module in modules:
        assert module in architecture, module


def _assert_commands(verbs: tuple[str, ...], commands: str) -> None:
    """Every verb appears in the generated command index."""
    for verb in verbs:
        assert f"seasonline {verb}`" in commands, verb


def _assert_documented(verbs: tuple[str, ...], *sources: str) -> None:
    """Every verb is registered and named in at least one source text."""
    assert_registered = {verb.name for verb in all_verbs()}
    for verb in verbs:
        assert verb in assert_registered, verb
        assert any(f"`{verb}" in assert_source for assert_source in sources), verb


def test_documented_verbs_exist_and_are_documented() -> None:
    readme, test_operations, test_commands = (_read("README.md"), _read("docs/operations.md"),
                                    _read("docs/commands.md"))
    _assert_documented(STANDINGS_ELIGIBILITY_VERBS + DISCIPLINE_VERBS, readme, test_operations)
    for test_verb in STANDINGS_ELIGIBILITY_VERBS + DISCIPLINE_VERBS:
        assert f"seasonline {test_verb}`" in test_commands, test_verb


def test_standings_views_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_tied = _payload(capsys, demo_db, "division", "tied-groups",
                    "--division-id", "1", "--as-of", "2026-09-30")
    assert test_tied["division"] == "Premier Division"
    test_form = _payload(capsys, demo_db, "team", "form-splits",
                    "--team-id", "1", "--as-of", "2026-09-30", "--window", "3")
    assert [row["split"] for row in test_form["splits"]] == ["all", "home", "away", "last_3"]
    test_audit = _payload(capsys, demo_db, "division", "table-audit",
                     "--division-id", "1", "--as-of", "2026-09-30")
    assert test_audit["deductions_reconcile_with_table"] is True
    test_projection = _payload(capsys, demo_db, "division", "projection",
                          "--division-id", "1", "--as-of", "2026-09-30", "--top-n", "1")
    test_leader = test_projection["teams"][0]
    assert test_leader["best_possible_position"] == 1
    assert test_leader["worst_possible_position"] >= 1
    # The documented summary roll-up is live on the seeded demo too:
    # the title race is open and every side is still alive for top 1.
    test_summary = test_projection["summary"]
    assert test_summary["title_race"] == "open"
    assert test_summary["alive_for_top_n"] == test_summary["teams"]
    assert test_summary["clinched_top_n"] == 0 and test_summary["eliminated_top_n"] == 0


def test_eligibility_views_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_window = _payload(capsys, demo_db, "season", "registration-window",
                      "--season-id", "1", "--on", "2026-08-15",
                      "--grace-days", "7", "--base-fee", "100.00")
    assert test_window["phase"] == "open" and test_window["fee_cents"] == 10000
    test_audit = _payload(capsys, demo_db, "registration", "audit",
                     "--division-id", "1", "--on", "2026-09-15")
    assert test_audit["registrations_checked"] > 0
    test_readiness = _payload(capsys, demo_db, "team", "squad-readiness",
                         "--team-id", "1", "--as-of", "2026-09-15", "--squad-size", "2")
    assert test_readiness["approved"] >= test_readiness["available"]
    test_waitlist = _payload(capsys, demo_db, "division", "waitlist-order",
                        "--division-id", "1", "--as-of", "2026-09-15")
    assert test_waitlist["waiting"] == [] and test_waitlist["next_to_offer"] is None


def test_discipline_views_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_board = _payload(capsys, demo_db, "case", "hearing-board", "--on", "2026-09-10")
    assert test_board["hearing_count"] == 0 and test_board["ready_count"] == 0
    test_scope = _payload(capsys, demo_db, "player", "suspension-scope",
                     "--player-id", "1", "--on", "2026-09-10")
    assert test_scope["banned"] is False and test_scope["total_remaining"] == 0
    test_cards = _payload(capsys, demo_db, "player", "card-accumulation",
                     "--player-id", "1", "--season-id", "1")
    assert test_cards["applied"] is False and test_cards["yellow_bans_outstanding"] == 0
    reported = _payload(capsys, demo_db, "case", "report",
                        "--offence", "dissent", "--reported-on", "2026-09-06",
                        "--player-id", "1", "--team-id", "1")
    test_preview = _payload(capsys, demo_db, "case", "sanction-preview",
                       "--case-id", str(reported["id"]), "--plea-stage", "at_charge")
    assert test_preview["offence"] == "dissent" and test_preview["prior_count"] == 0
    assert test_preview["tariff_available"] is True
    window = _payload(capsys, demo_db, "case", "appeal-window", "--case-id", str(reported["id"]),
                      "--decided-on", "2026-09-11", "--as-of", "2026-09-14")
    assert window["appeal_deadline"] == "2026-09-18"
    assert window["open"] is True and window["days_remaining"] == 4


PORTABILITY_VERBS = ("bundle validate", "bundle plan", "bundle manifest", "bundle page",
    "bundle dry-run", "bundle compare", "backup-verify",
    "backup-restore-proof", "audit trail", "audit segment",
    "audit entity", "integrity proof", "integrity repair-proof",
    "season export", "season verify-bundle",)


LIBRARY_VIEWS = ("bundle_views.import_readiness", "backup_views.restore_readiness",
    "backup_views.compare_backups", "bundle_views.retry_bundle",
    "audit_views.actor_activity", "audit_views.chain_head",
    "season_bundle.archive_summary", "season_bundle.archive_readiness",)

MATCHDAY_VERBS = ("team-sheet submit", "team-sheet lock", "team-sheet withdraw",
    "fixture lineup-check", "fixture substitution", "incident report",
    "result correct", "result confirmation",)

def test_portability_verbs_documented() -> None:
    test_readme, operations, test_architecture = (_read("README.md"), _read("docs/operations.md"),
                                        _read("docs/architecture.md"))
    _assert_documented(PORTABILITY_VERBS, operations)
    _assert_modules(("bundle_views.py", "backup_views.py", "audit_views.py",
                   "integrity_proofs.py", "season_bundle.py"), test_architecture)
    assert "Portability, backups and audit evidence" in test_readme


def test_library_views_documented() -> None:
    test_operations = _read("docs/operations.md")
    for test_view in LIBRARY_VIEWS:
        assert f"`{test_view}`" in test_operations, test_view
        module_name, _, test_function_name = test_view.partition(".")
        test_module = __import__(f"seasonline.{module_name}", fromlist=[test_function_name])
        assert callable(getattr(test_module, test_function_name)), test_view


def test_matchday_verbs_documented() -> None:
    test_readme, test_operations, test_architecture, test_commands = _doc_texts()
    _assert_documented(MATCHDAY_VERBS, test_readme, test_operations)
    _assert_commands(MATCHDAY_VERBS, test_commands)
    _assert_modules(("domain_sheets.py", "matchday_sheets.py",
                   "matchday_changes.py", "matchday_planning.py"), test_architecture)
    for test_phrase in ("five-substitution, three-window", "confirm-by (7 days)",
                   "dispute/correct-by (14 days)"):
        assert test_phrase in test_readme, test_phrase
    for test_code in ("sheet_missing", "clearance_not_valid", "substitution_not_legal"):
        assert f"`{test_code}`" in test_operations, test_code


CLOSEOUT_VERBS = ("bracket honours", "season honours-roll",
    "invoice write-off-request", "write-off decide", "fees settlement-plan",
)


def test_closeout_verbs_documented() -> None:
    test_readme, test_operations, test_architecture, test_commands = _doc_texts()
    _assert_documented(CLOSEOUT_VERBS, test_readme, test_operations)
    _assert_commands(CLOSEOUT_VERBS, test_commands)
    _assert_modules(("playoff_honours.py", "playoff_ceremony.py",
                   "fees_writeoff.py", "writeoff_workflow.py",
                   "fees_settlement.py", "settlement_plan.py",
                   "fees_refund_waterfall.py", "refund_party.py",
                   "fees_closeout.py"), test_architecture)
    assert "Playoff honours and fees closeout" in test_readme
    for test_code in ("honours_blocked", "ceremony_exists",
                 "approver_same_as_requester", "settlement_blocked", "refund_blocked"):
        assert f"`{test_code}`" in test_operations, test_code


LOAN_SAFEGUARDING_VERBS = ("team emergency-loan", "transfer recall-check",
    "season archive-audit", "incident closure-check",
    "incident referral-escalation", "season cup-displacement",
    "season goalkeeper-cover", "season recall-queue",
    "season handover-readiness", "team loan-cover",
    "incident closure-queue", "team emergency-candidates",
    "transfer recall-impact", "season archive-compare", "incident escalation-queue",
)


def test_loan_safeguarding_verbs_documented() -> None:
    test_loan_readme = _read("README.md")
    test_loan_operations = _read("docs/operations.md")
    test_loan_commands = _read("docs/commands.md")
    _assert_documented(LOAN_SAFEGUARDING_VERBS, test_loan_readme, test_loan_operations)
    for test_documented_verb in LOAN_SAFEGUARDING_VERBS:
        assert f"seasonline {test_documented_verb}`" in test_loan_commands, test_documented_verb
    assert f"{catalogue_commands()} commands" in test_loan_readme
    assert f"{catalogue_commands()} commands" in test_loan_commands


def test_loan_boards_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_cover_payload = _payload(capsys, demo_db, "season", "goalkeeper-cover", "--season-id", "1",
                             "--as-of", "2026-10-15")
    assert test_cover_payload["teams"] == len(test_cover_payload["cover"])
    test_queue_payload = _payload(capsys, demo_db, "season", "recall-queue",
                             "--season-id", "1", "--as-of", "2027-01-20")
    assert test_queue_payload["loans"] == len(test_queue_payload["queue"])
    test_displacement_payload = _payload(
        capsys, demo_db, "season", "cup-displacement", "--season-id", "1", "--as-of", "2026-09-01")
    assert test_displacement_payload["displaced"] == (
        test_displacement_payload["rebooked"] + test_displacement_payload["no_slot"])
    test_handover_payload = _payload(capsys, demo_db, "season", "handover-readiness",
        "--season-id", "1", "--as-of", "2027-06-01")
    assert test_handover_payload["archive_judged"] is False
    assert test_handover_payload["archive_complete"] is None


def test_safeguarding_queues_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_closure_payload = _payload(
        capsys, demo_db, "incident", "closure-queue", "--as-of", "2026-09-20")
    assert test_closure_payload["open_incidents"] == len(test_closure_payload["queue"])
    test_escalation_payload = _payload(
        capsys, demo_db, "incident", "escalation-queue", "--as-of", "2026-09-20")
    assert test_escalation_payload["open_incidents"] == len(test_escalation_payload["queue"])
    assert test_escalation_payload["current_rung"] == "club_welfare_officer"


def test_documented_catalogue_counts_match_registry() -> None:
    test_registry_names = [test_verb.name for test_verb in all_verbs()]
    assert len(test_registry_names) == catalogue_commands()
    assert len(set(test_registry_names)) == catalogue_commands()
    for test_loan_verb_name in LOAN_SAFEGUARDING_VERBS:
        assert test_registry_names.count(test_loan_verb_name) == 1


def test_completion_integrity_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    test_expiry_payload = _payload(capsys, demo_db, "season", "registration-expiry",
                              "--season-id", "1", "--as-of", "2026-09-01")
    assert sum(test_expiry_payload["buckets"].values()) == test_expiry_payload["total"]
    test_homegrown_payload = _payload(capsys, demo_db, "season", "homegrown-board",
                                 "--season-id", "1", "--as-of", "2026-09-01")
    assert test_homegrown_payload["teams"] == len(test_homegrown_payload["lines"])
    test_closeout_payload = _payload(capsys, demo_db, "season", "closeout-readiness",
                                "--season-id", "1", "--as-of", "2026-09-01")
    assert [test_row["section"] for test_row in test_closeout_payload["sections"]] == [
        "fees", "discipline", "archive", "honours"]
    test_cert_payload = _payload(capsys, demo_db, "document",
                            "certification-forecast", "--as-of", "2026-09-01")
    assert sum(test_cert_payload["buckets"].values()) == test_cert_payload["total"]
    test_coverage_payload = _payload(capsys, demo_db, "division",
                                "official-coverage", "--division-id", "1",
                                "--as-of", "2026-09-01")
    assert test_coverage_payload["required_level"] >= 1
    test_cup_payload = _payload(capsys, demo_db, "season", "cup-completion", *SEASON_AS_OF_ARGS)
    assert test_cup_payload["brackets"] == len(test_cup_payload["cups"])


GATE_MEDIA_VERBS = ("season gate-capacity", "season ticket-mix", "season gate-split",
    "season complimentary-audit", "season turnstile-variance",
    "season gate-concentration", "season gate-forecast", "season broadcast-slots",
    "season kickoff-windows", "season media-blackout", "season featured-fixtures",
    "season broadcast-displacement", "season evening-floodlights",
    "season slot-balance")


def test_gate_media_verbs_documented() -> None:
    gate_readme, gate_operations = _read("README.md"), _read("docs/operations.md")
    _assert_documented(GATE_MEDIA_VERBS, gate_readme, gate_operations)
    gate_commands = _read("docs/commands.md")
    for gate_verb in GATE_MEDIA_VERBS:
        assert f"seasonline {gate_verb}`" in gate_commands, gate_verb


def test_gate_media_verbs_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    gate_cap = _payload(capsys, demo_db, "season", "gate-capacity", *SEASON_AS_OF_ARGS)
    assert gate_cap["gate_cents"] == 500000 and gate_cap["fixtures"] == 2
    gate_mix = _payload(capsys, demo_db, "season", "ticket-mix", *SEASON_AS_OF_ARGS)
    assert gate_mix["gate_cents"] == 480000 and gate_mix["complimentary"] == 50
    gate_split = _payload(capsys, demo_db, "season", "gate-split", *SEASON_AS_OF_ARGS)
    assert gate_split["home_cents"] + gate_split["away_cents"] \
        + gate_split["levy_cents"] == gate_split["gate_cents"]
    media_slots = _payload(capsys, demo_db, "season", "broadcast-slots", *SEASON_AS_OF_ARGS)
    assert media_slots["slots"] >= 1
    media_balance = _payload(capsys, demo_db, "season", "slot-balance", *SEASON_AS_OF_ARGS)
    assert media_balance["prime_starved"] == media_balance["clubs"]
