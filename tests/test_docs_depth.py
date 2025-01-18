"""Documented standings/eligibility/discipline verbs, verified live.

The README and operations guide name these verbs; this suite proves
each documented example actually runs against the seeded demo and
that the docs cannot drift from the registry unnoticed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from seasonline.cli_registry import all_verbs
from tests.factories import catalogue_commands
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


def _assert_documented(verbs: tuple[str, ...], *sources: str) -> None:
    """Every verb is registered and named in at least one source text."""
    registered = {verb.name for verb in all_verbs()}
    for verb in verbs:
        assert verb in registered, verb
        assert any(f"`{verb}" in source for source in sources), verb


def test_documented_verbs_exist_and_are_documented() -> None:
    readme, operations, commands = (_read("README.md"), _read("docs/operations.md"),
                                    _read("docs/commands.md"))
    _assert_documented(STANDINGS_ELIGIBILITY_VERBS + DISCIPLINE_VERBS, readme, operations)
    for verb in STANDINGS_ELIGIBILITY_VERBS + DISCIPLINE_VERBS:
        assert f"seasonline {verb}`" in commands, verb


def test_standings_views_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    tied = _payload(capsys, demo_db, "division", "tied-groups",
                    "--division-id", "1", "--as-of", "2026-09-30")
    assert tied["division"] == "Premier Division"
    form = _payload(capsys, demo_db, "team", "form-splits",
                    "--team-id", "1", "--as-of", "2026-09-30", "--window", "3")
    assert [row["split"] for row in form["splits"]] == ["all", "home", "away", "last_3"]
    audit = _payload(capsys, demo_db, "division", "table-audit",
                     "--division-id", "1", "--as-of", "2026-09-30")
    assert audit["deductions_reconcile_with_table"] is True
    projection = _payload(capsys, demo_db, "division", "projection",
                          "--division-id", "1", "--as-of", "2026-09-30", "--top-n", "1")
    leader = projection["teams"][0]
    assert leader["best_possible_position"] == 1
    assert leader["worst_possible_position"] >= 1
    # The documented summary roll-up is live on the seeded demo too:
    # the title race is open and every side is still alive for top 1.
    summary = projection["summary"]
    assert summary["title_race"] == "open"
    assert summary["alive_for_top_n"] == summary["teams"]
    assert summary["clinched_top_n"] == 0
    assert summary["eliminated_top_n"] == 0


def test_eligibility_views_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    window = _payload(capsys, demo_db, "season", "registration-window",
                      "--season-id", "1", "--on", "2026-08-15",
                      "--grace-days", "7", "--base-fee", "100.00")
    assert window["phase"] == "open" and window["fee_cents"] == 10000
    audit = _payload(capsys, demo_db, "registration", "audit",
                     "--division-id", "1", "--on", "2026-09-15")
    assert audit["registrations_checked"] > 0
    readiness = _payload(capsys, demo_db, "team", "squad-readiness",
                         "--team-id", "1", "--as-of", "2026-09-15", "--squad-size", "2")
    assert readiness["approved"] >= readiness["available"]
    waitlist = _payload(capsys, demo_db, "division", "waitlist-order",
                        "--division-id", "1", "--as-of", "2026-09-15")
    assert waitlist["waiting"] == [] and waitlist["next_to_offer"] is None


def test_discipline_views_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    board = _payload(capsys, demo_db, "case", "hearing-board", "--on", "2026-09-10")
    assert board["hearing_count"] == 0 and board["ready_count"] == 0
    scope = _payload(capsys, demo_db, "player", "suspension-scope",
                     "--player-id", "1", "--on", "2026-09-10")
    assert scope["banned"] is False and scope["total_remaining"] == 0
    cards = _payload(capsys, demo_db, "player", "card-accumulation",
                     "--player-id", "1", "--season-id", "1")
    assert cards["applied"] is False
    assert cards["yellow_bans_outstanding"] == 0
    reported = _payload(capsys, demo_db, "case", "report",
                        "--offence", "dissent", "--reported-on", "2026-09-06",
                        "--player-id", "1", "--team-id", "1")
    preview = _payload(capsys, demo_db, "case", "sanction-preview",
                       "--case-id", str(reported["id"]), "--plea-stage", "at_charge")
    assert preview["offence"] == "dissent"
    assert preview["prior_count"] == 0
    assert preview["tariff_available"] is True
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
    readme, operations, architecture = (_read("README.md"), _read("docs/operations.md"),
                                        _read("docs/architecture.md"))
    _assert_documented(PORTABILITY_VERBS, operations)
    for module in ("bundle_views.py", "backup_views.py", "audit_views.py",
                   "integrity_proofs.py", "season_bundle.py"):
        assert module in architecture, module
    assert "Portability, backups and audit evidence" in readme


def test_library_views_documented() -> None:
    operations = _read("docs/operations.md")
    for view in LIBRARY_VIEWS:
        assert f"`{view}`" in operations, view
        module_name, _, function_name = view.partition(".")
        module = __import__(f"seasonline.{module_name}", fromlist=[function_name])
        assert callable(getattr(module, function_name)), view


def test_matchday_verbs_documented() -> None:
    readme = _read("README.md")
    operations = _read("docs/operations.md")
    architecture = _read("docs/architecture.md")
    commands = _read("docs/commands.md")
    _assert_documented(MATCHDAY_VERBS, readme, operations)
    for verb in MATCHDAY_VERBS:
        assert f"seasonline {verb}`" in commands, verb
    for module in ("domain_sheets.py", "matchday_sheets.py",
                   "matchday_changes.py", "matchday_planning.py"):
        assert module in architecture, module
    for phrase in ("five-substitution, three-window", "confirm-by (7 days)",
                   "dispute/correct-by (14 days)"):
        assert phrase in readme, phrase
    for code in ("sheet_missing", "clearance_not_valid", "substitution_not_legal"):
        assert f"`{code}`" in operations, code


CLOSEOUT_VERBS = ("bracket honours", "season honours-roll",
    "invoice write-off-request", "write-off decide", "fees settlement-plan",
)


def test_closeout_verbs_documented() -> None:
    readme = _read("README.md")
    operations = _read("docs/operations.md")
    architecture = _read("docs/architecture.md")
    commands = _read("docs/commands.md")
    _assert_documented(CLOSEOUT_VERBS, readme, operations)
    for verb in CLOSEOUT_VERBS:
        assert f"seasonline {verb}`" in commands, verb
    for module in ("playoff_honours.py", "playoff_ceremony.py",
                   "fees_writeoff.py", "writeoff_workflow.py",
                   "fees_settlement.py", "settlement_plan.py",
                   "fees_refund_waterfall.py", "refund_party.py", "fees_closeout.py"):
        assert module in architecture, module
    assert "Playoff honours and fees closeout" in readme
    for code in ("honours_blocked", "ceremony_exists",
                 "approver_same_as_requester", "settlement_blocked", "refund_blocked"):
        assert f"`{code}`" in operations, code


LOAN_SAFEGUARDING_VERBS = ("team emergency-loan", "transfer recall-check",
    "season archive-audit", "incident closure-check",
    "incident referral-escalation", "season cup-displacement",
    "season goalkeeper-cover", "season recall-queue",
    "season handover-readiness", "team loan-cover",
    "incident closure-queue", "team emergency-candidates",
    "transfer recall-impact", "season archive-compare", "incident escalation-queue",
)


def test_loan_safeguarding_verbs_documented() -> None:
    loan_readme = _read("README.md")
    loan_operations = _read("docs/operations.md")
    loan_commands = _read("docs/commands.md")
    _assert_documented(LOAN_SAFEGUARDING_VERBS, loan_readme, loan_operations)
    for documented_verb in LOAN_SAFEGUARDING_VERBS:
        assert f"seasonline {documented_verb}`" in loan_commands, documented_verb
    assert f"{catalogue_commands()} commands" in loan_readme
    assert f"{catalogue_commands()} commands" in loan_commands


def test_loan_boards_on_seeded_demo(demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    cover_payload = _payload(capsys, demo_db, "season", "goalkeeper-cover", "--season-id", "1",
                             "--as-of", "2026-10-15")
    assert cover_payload["teams"] == len(cover_payload["cover"])
    queue_payload = _payload(capsys, demo_db, "season", "recall-queue",
                             "--season-id", "1", "--as-of", "2027-01-20")
    assert queue_payload["loans"] == len(queue_payload["queue"])
    displacement_payload = _payload(
        capsys, demo_db, "season", "cup-displacement", "--season-id", "1", "--as-of", "2026-09-01")
    assert displacement_payload["displaced"] == (
        displacement_payload["rebooked"] + displacement_payload["no_slot"])
    handover_payload = _payload(capsys, demo_db, "season", "handover-readiness",
        "--season-id", "1", "--as-of", "2027-06-01")
    assert handover_payload["archive_judged"] is False
    assert handover_payload["archive_complete"] is None


def test_safeguarding_queues_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    closure_payload = _payload(
        capsys, demo_db, "incident", "closure-queue", "--as-of", "2026-09-20")
    assert closure_payload["open_incidents"] == len(closure_payload["queue"])
    escalation_payload = _payload(
        capsys, demo_db, "incident", "escalation-queue", "--as-of", "2026-09-20")
    assert escalation_payload["open_incidents"] == len(escalation_payload["queue"])
    assert escalation_payload["current_rung"] == "club_welfare_officer"


def test_documented_catalogue_counts_match_registry() -> None:
    registry_names = [verb.name for verb in all_verbs()]
    assert len(registry_names) == catalogue_commands()
    assert len(set(registry_names)) == catalogue_commands()
    for loan_verb_name in LOAN_SAFEGUARDING_VERBS:
        assert registry_names.count(loan_verb_name) == 1


def test_completion_integrity_verbs_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    expiry_payload = _payload(capsys, demo_db, "season", "registration-expiry",
                              "--season-id", "1", "--as-of", "2026-09-01")
    assert sum(expiry_payload["buckets"].values()) == expiry_payload["total"]
    homegrown_payload = _payload(capsys, demo_db, "season", "homegrown-board",
                                 "--season-id", "1", "--as-of", "2026-09-01")
    assert homegrown_payload["teams"] == len(homegrown_payload["lines"])
    closeout_payload = _payload(capsys, demo_db, "season", "closeout-readiness",
                                "--season-id", "1", "--as-of", "2026-09-01")
    assert [row["section"] for row in closeout_payload["sections"]] == [
        "fees", "discipline", "archive", "honours"]
    cert_payload = _payload(capsys, demo_db, "document",
                            "certification-forecast", "--as-of", "2026-09-01")
    assert sum(cert_payload["buckets"].values()) == cert_payload["total"]
    coverage_payload = _payload(capsys, demo_db, "division",
                                "official-coverage", "--division-id", "1",
                                "--as-of", "2026-09-01")
    assert coverage_payload["required_level"] >= 1
    cup_payload = _payload(capsys, demo_db, "season", "cup-completion",
                           "--season-id", "1", "--as-of", "2026-09-01")
    assert cup_payload["brackets"] == len(cup_payload["cups"])
