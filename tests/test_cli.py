import json
from pathlib import Path

import pytest

from seasonline.cli import run


@pytest.fixture()
def db(tmp_path: Path) -> str:
    return str(tmp_path / "cli.db")


def _run(db: str, *args: str, role: str = "admin") -> int:
    return run(["--db", db, "--actor", "secretary", "--role", role, *args])


def test_init_seed_standings_flow(
    db: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    capsys.readouterr()
    assert _run(db, "--json", "standings", "--division-id", "1",
                "--as-of", "2026-09-30") == 0
    payload = json.loads(capsys.readouterr().out)
    rows = payload if isinstance(payload, list) else payload["rows"]
    assert rows[0]["team"] == "Eastvale Rovers"
    assert rows[0]["points"] == 3


def test_role_gate_refuses_operator_admin_verb(
    db: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo", role="operator") == 1
    assert "role" in capsys.readouterr().err.lower()


def test_blank_actor_is_input_error(db: str) -> None:
    assert run(["--db", db, "--actor", "  ", "health"]) == 2


def test_generic_entity_crud(db: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "league", "add", "--name", "City League",
                "--code", "CL", "--sport", "football") == 0
    capsys.readouterr()
    assert _run(db, "--json", "league", "list") == 0
    payload = json.loads(capsys.readouterr().out)
    rows = payload if isinstance(payload, list) else payload["rows"]
    assert [row["code"] for row in rows] == ["CL"]
    assert _run(db, "league", "show", "1") == 0
    assert "City League" in capsys.readouterr().out


def test_unknown_field_value_refused(db: str) -> None:
    assert _run(db, "init") == 0
    # Fractional cents are refused at parse time, never rounded.
    assert _run(db, "seed-demo") == 0
    assert _run(
        db, "payment", "record", "--received-on", "2026-08-10",
        "--amount", "10.005", "--team-id", "1",
    ) == 2


def test_commands_health_audit_report(
    db: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    capsys.readouterr()
    assert _run(db, "commands") == 0
    commands = capsys.readouterr().out
    assert "booking request" in commands
    assert "standings" in commands
    assert _run(db, "--json", "health") == 0
    health = json.loads(capsys.readouterr().out)
    assert health["status"] == "ok"
    assert health["entities"]["team"] == 4
    assert _run(db, "audit", "verify") == 0
    audit_out = capsys.readouterr().out
    assert "ok" in audit_out and "yes" in audit_out
    assert _run(db, "integrity", "check") == 0
    capsys.readouterr()
    assert _run(db, "report", "list") == 0
    assert "fixtures-by-round" in capsys.readouterr().out
    assert _run(db, "report", "run", "--name", "fixtures-by-round",
                "--division-id", "1") == 0
    assert "Eastvale Rovers" in capsys.readouterr().out


def test_domain_refusal_exit_one_and_booking_verb(
    db: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    capsys.readouterr()
    # Pitch 1 hosts a fixture 2026-09-05 15:00; overlapping booking refuses.
    assert _run(
        db, "booking", "request", "--venue-id", "1",
        "--booked-on", "2026-09-05", "--starts-at", "16:00",
        "--ends-at", "18:00", "--pitch", "1",
    ) == 1
    assert "booking_conflict" in capsys.readouterr().err
    assert _run(
        db, "booking", "request", "--venue-id", "1",
        "--booked-on", "2026-09-06", "--starts-at", "10:00",
        "--ends-at", "12:00", "--pitch", "1", "--purpose", "training",
    ) == 0
    assert "requested" in capsys.readouterr().out
