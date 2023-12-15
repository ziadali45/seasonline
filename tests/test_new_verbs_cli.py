"""CLI surface for the round-3 playoff and fees verbs on demo data."""

import json
from pathlib import Path

import pytest

from seasonline.cli import run


@pytest.fixture()
def demo_db(tmp_path: Path) -> str:
    path = str(tmp_path / "verbs.db")
    for verb in ("init", "seed-demo"):
        assert run(["--db", path, "--actor", "secretary",
                    "--role", "admin", verb]) == 0
    return path


def _verb(capsys: pytest.CaptureFixture[str], db: str,
          *args: str) -> dict:
    capsys.readouterr()
    code = run(["--db", db, "--actor", "secretary", "--role", "admin",
                "--json", *args])
    assert code == 0, args
    return json.loads(capsys.readouterr().out)


def test_fees_verbs_on_demo(demo_db: str,
                            capsys: pytest.CaptureFixture[str]) -> None:
    escalation = _verb(capsys, demo_db, "fees", "escalation",
                       "--as-of", "2026-10-01")
    assert escalation["open_balance_cents"] == 200000
    ageing = _verb(capsys, demo_db, "fees", "ageing",
                   "--as-of", "2026-10-01", "--season-id", "1")
    assert ageing["open_balance_cents"] == 200000
    rollup = _verb(capsys, demo_db, "fees", "rollup",
                   "--season-id", "1", "--as-of", "2026-10-01")
    assert rollup["team_totals"]["billed_cents"] == 200000
    assert rollup["player_totals"]["billed_cents"] == 0
    closeout = _verb(capsys, demo_db, "season", "fees",
                     "--season-id", "1", "--as-of", "2026-10-01")
    assert closeout["blockers"] == ["unsettled_fees_cents:200000"]
    waterfall = _verb(capsys, demo_db, "payment", "waterfall",
                      "--amount", "100.00", "--team-id", "1")
    assert waterfall["allocations"][0]["amount_cents"] == 10000
    plan = _verb(capsys, demo_db, "invoice", "plan-status",
                 "--invoice-id", "1", "--count", "2",
                 "--first-due", "2026-09-19", "--as-of", "2026-10-01")
    assert plan["missed_count"] == 1
    assert plan["catch_up_cents"] == 25000


def test_bracket_verbs_on_demo(demo_db: str,
                               capsys: pytest.CaptureFixture[str]) -> None:
    created = _verb(capsys, demo_db, "bracket", "create",
                    "--division-id", "1", "--name", "Demo Cup",
                    "--seeds", "3", "--legs", "2", "--away-goals")
    bracket_id = str(created["id"])
    _verb(capsys, demo_db, "bracket", "seed", "--bracket-id", bracket_id,
          "--as-of", "2026-09-30")
    summary = _verb(capsys, demo_db, "bracket", "summary",
                    "--bracket-id", bracket_id)
    assert len(summary["alive"]) == 3
    assert summary["rounds"][0]["byes"] == 1
    eligibility = _verb(capsys, demo_db, "bracket", "eligibility",
                        "--bracket-id", bracket_id,
                        "--lock-on", "2026-09-01")
    assert eligibility["total_eligible"] == 18
    assert eligibility["total_locked_out"] == 0


def test_more_fees_verbs_on_demo(demo_db: str,
                                capsys: pytest.CaptureFixture[str]) -> None:
    rescheduled = _verb(
        capsys, demo_db, "invoice", "plan-reschedule",
        "--invoice-id", "1", "--count", "2", "--first-due", "2026-09-19",
        "--new-count", "4", "--new-first-due", "2026-11-01",
        "--as-of", "2026-10-01")
    assert rescheduled["rescheduled_cents"] == 50000
    assert rescheduled["catch_up_cents"] == 25000
    assert [row["amount_cents"]
            for row in rescheduled["instalments"]] == [12500] * 4
    charged = _verb(capsys, demo_db, "fees", "late-tiered",
                    "--as-of", "2026-10-01")
    assert [row["amount_cents"] for row in charged] == [1250] * 4
    team_ageing = _verb(capsys, demo_db, "fees", "ageing",
                        "--as-of", "2026-11-01", "--team-id", "1")
    assert team_ageing["open_balance_cents"] == 51250
    buckets = {row["label"]: row["cents"]
               for row in team_ageing["ageing"]["buckets"]}
    assert buckets["days_31_60"] == 51250


def test_bracket_tie_and_award_refusal_cli(
        demo_db: str, capsys: pytest.CaptureFixture[str]) -> None:
    created = _verb(capsys, demo_db, "bracket", "create",
                    "--division-id", "1", "--name", "Tie Cup",
                    "--seeds", "4", "--third-place")
    cup_id = str(created["id"])
    seeded = _verb(capsys, demo_db, "bracket", "seed",
                   "--bracket-id", cup_id, "--as-of", "2026-09-30")
    semi = next(row for row in seeded
                if row["round_name"] == "semi-final")
    capsys.readouterr()
    award_code = run(["--db", demo_db, "--actor", "secretary",
                      "--role", "admin", "bracket", "award",
                      "--bracket-id", cup_id,
                      "--awarded-on", "2026-10-20"])
    assert award_code == 1
    assert "bracket_not_complete" in capsys.readouterr().err
    winner = _verb(capsys, demo_db, "bracket", "winner",
                   "--slot-id", str(semi["id"]),
                   "--winner-team-id", str(semi["home_team_id"]))
    assert winner["advanced_to"] is not None


def test_catalogue_counts_cli(demo_db: str,
                              capsys: pytest.CaptureFixture[str]) -> None:
    demo_health = _verb(capsys, demo_db, "health")
    assert demo_health["entities"]["team"] == 4
    catalogue = _verb(capsys, demo_db, "commands")
    names = ({row["command"] for row in catalogue}
             if isinstance(catalogue, list) else set(catalogue))
    assert "fees ageing" in names
    assert "bracket summary" in names
    assert "season fees" in names
