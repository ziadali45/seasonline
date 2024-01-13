"""Documented standings/eligibility/discipline verbs, verified live.

The README and operations guide name these verbs; this suite proves
each documented example actually runs against the seeded demo and
that the docs cannot drift from the registry unnoticed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from seasonline.cli_registry import all_verbs
from tests.factories import cli_json as _payload

ROOT = Path(__file__).resolve().parent.parent

STANDINGS_ELIGIBILITY_VERBS = (
    "division tied-groups", "team form-splits", "division table-audit",
    "result impact", "player age-band", "season registration-window",
    "division waitlist-order", "team squad-readiness",
    "player transfer-check", "registration audit",
)

DISCIPLINE_VERBS = (
    "player suspension-scope", "case sanction-preview",
    "player card-accumulation", "case appeal-window",
    "case hearing-board",
)




def test_documented_verbs_exist_and_are_documented() -> None:
    registered = {verb.name for verb in all_verbs()}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    operations = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    commands = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    for verb in STANDINGS_ELIGIBILITY_VERBS + DISCIPLINE_VERBS:
        assert verb in registered, verb
        assert f"`{verb}" in readme or f"`{verb}" in operations, verb
        assert f"seasonline {verb}`" in commands, verb


def test_standings_views_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    tied = _payload(capsys, demo_db, "division", "tied-groups",
                    "--division-id", "1", "--as-of", "2026-09-30")
    assert tied["division"] == "Premier Division"
    form = _payload(capsys, demo_db, "team", "form-splits",
                    "--team-id", "1", "--as-of", "2026-09-30",
                    "--window", "3")
    assert [row["split"] for row in form["splits"]] == [
        "all", "home", "away", "last_3"]
    audit = _payload(capsys, demo_db, "division", "table-audit",
                     "--division-id", "1", "--as-of", "2026-09-30")
    assert audit["deductions_reconcile_with_table"] is True
    projection = _payload(capsys, demo_db, "division", "projection",
                          "--division-id", "1", "--as-of", "2026-09-30",
                          "--top-n", "1")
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
                         "--team-id", "1", "--as-of", "2026-09-15",
                         "--squad-size", "2")
    assert readiness["approved"] >= readiness["available"]
    waitlist = _payload(capsys, demo_db, "division", "waitlist-order",
                        "--division-id", "1", "--as-of", "2026-09-15")
    assert waitlist["waiting"] == [] and waitlist["next_to_offer"] is None


def test_discipline_views_on_seeded_demo(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    board = _payload(capsys, demo_db, "case", "hearing-board",
                     "--on", "2026-09-10")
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
                       "--case-id", str(reported["id"]),
                       "--plea-stage", "at_charge")
    assert preview["offence"] == "dissent"
    assert preview["prior_count"] == 0
    assert preview["tariff_available"] is True
    window = _payload(capsys, demo_db, "case", "appeal-window",
                      "--case-id", str(reported["id"]),
                      "--decided-on", "2026-09-11", "--as-of", "2026-09-14")
    assert window["appeal_deadline"] == "2026-09-18"
    assert window["open"] is True and window["days_remaining"] == 4


PORTABILITY_VERBS = (
    "bundle validate", "bundle plan", "bundle manifest", "bundle page",
    "bundle dry-run", "bundle compare", "backup-verify",
    "backup-restore-proof", "audit trail", "audit segment",
    "audit entity", "integrity proof", "integrity repair-proof",
    "season export", "season verify-bundle",
)


def test_portability_verbs_documented() -> None:
    registered = {verb.name for verb in all_verbs()}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    operations = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    for verb in PORTABILITY_VERBS:
        assert verb in registered, verb
        assert f"`{verb}" in operations, verb
    for module in ("bundle_views.py", "backup_views.py", "audit_views.py",
                   "integrity_proofs.py", "season_bundle.py"):
        assert module in architecture, module
    assert "Portability, backups and audit evidence" in readme


LIBRARY_VIEWS = (
    "bundle_views.import_readiness", "backup_views.restore_readiness",
    "backup_views.compare_backups", "bundle_views.retry_bundle",
    "audit_views.actor_activity", "audit_views.chain_head",
    "season_bundle.archive_summary", "season_bundle.archive_readiness",
)


def test_library_readiness_views_documented() -> None:
    operations = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    for view in LIBRARY_VIEWS:
        assert f"`{view}`" in operations, view
        module_name, _, function_name = view.partition(".")
        module = __import__(f"seasonline.{module_name}", fromlist=[function_name])
        assert callable(getattr(module, function_name)), view
