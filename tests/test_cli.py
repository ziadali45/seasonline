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
