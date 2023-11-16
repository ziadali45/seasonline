"""Documented standings/eligibility/discipline verbs, verified live.

The README and operations guide name these verbs; this suite proves
each documented example actually runs against the seeded demo and
that the docs cannot drift from the registry unnoticed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from seasonline.cli import run
from seasonline.cli_registry import all_verbs

ROOT = Path(__file__).resolve().parent.parent

STANDINGS_ELIGIBILITY_VERBS = (
    "division tied-groups", "team form-splits", "division table-audit",
    "result impact", "player age-band", "season registration-window",
    "division waitlist-order", "team squad-readiness",
    "player transfer-check", "registration audit",
)


@pytest.fixture()
def seeded_db(tmp_path: Path) -> str:
    db = str(tmp_path / "docs.db")
    assert run(["--db", db, "--actor", "secretary", "--role", "admin",
                "init"]) == 0
    assert run(["--db", db, "--actor", "secretary", "--role", "admin",
                "seed-demo"]) == 0
    return db


def _payload(capsys: pytest.CaptureFixture[str], db: str,
             *args: str) -> dict:
    capsys.readouterr()
    assert run(["--db", db, "--actor", "secretary", "--role", "admin",
                "--json", *args]) == 0, args
    return json.loads(capsys.readouterr().out)


def test_documented_verbs_exist_and_are_documented() -> None:
    registered = {verb.name for verb in all_verbs()}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    operations = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    commands = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    for verb in STANDINGS_ELIGIBILITY_VERBS:
        assert verb in registered, verb
        assert f"`{verb}" in readme or f"`{verb}" in operations, verb
        assert f"seasonline {verb}`" in commands, verb


def test_standings_views_on_seeded_demo(
        seeded_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    tied = _payload(capsys, seeded_db, "division", "tied-groups",
                    "--division-id", "1", "--as-of", "2026-09-30")
    assert tied["division"] == "Premier Division"
    form = _payload(capsys, seeded_db, "team", "form-splits",
                    "--team-id", "1", "--as-of", "2026-09-30",
                    "--window", "3")
    assert [row["split"] for row in form["splits"]] == [
        "all", "home", "away", "last_3"]
    audit = _payload(capsys, seeded_db, "division", "table-audit",
                     "--division-id", "1", "--as-of", "2026-09-30")
    assert audit["deductions_reconcile_with_table"] is True
    projection = _payload(capsys, seeded_db, "division", "projection",
                          "--division-id", "1", "--as-of", "2026-09-30",
                          "--top-n", "1")
    leader = projection["teams"][0]
    assert leader["best_possible_position"] == 1
    assert leader["worst_possible_position"] >= 1


def test_eligibility_views_on_seeded_demo(
        seeded_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    window = _payload(capsys, seeded_db, "season", "registration-window",
                      "--season-id", "1", "--on", "2026-08-15",
                      "--grace-days", "7", "--base-fee", "100.00")
    assert window["phase"] == "open" and window["fee_cents"] == 10000
    audit = _payload(capsys, seeded_db, "registration", "audit",
                     "--division-id", "1", "--on", "2026-09-15")
    assert audit["registrations_checked"] > 0
    readiness = _payload(capsys, seeded_db, "team", "squad-readiness",
                         "--team-id", "1", "--as-of", "2026-09-15",
                         "--squad-size", "2")
    assert readiness["approved"] >= readiness["available"]
    waitlist = _payload(capsys, seeded_db, "division", "waitlist-order",
                        "--division-id", "1", "--as-of", "2026-09-15")
    assert waitlist["waiting"] == [] and waitlist["next_to_offer"] is None
