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


@pytest.fixture()
def seeded(db: str) -> str:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    return db


def test_cli_read_verbs_on_demo(
    seeded: str, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    cases = [
        (("division", "outcomes", "--division-id", "1",
          "--as-of", "2026-09-30"), "Eastvale Rovers"),
        (("team", "statement", "--team-id", "1", "--season-id", "1",
          "--as-of", "2026-09-30"), "Northgate United"),
        (("official", "statement", "--official-id", "1",
          "--season-id", "1"), "total_cents"),
        (("fixture", "readiness", "--fixture-id", "3",
          "--as-of", "2026-09-01"), "blockers"),
        (("clearance", "missing", "--season-id", "1",
          "--as-of", "2026-09-05"), "full_name"),
        (("team", "squad", "--team-id", "1", "--season-id", "1"),
         "shirt_number"),
        (("team", "roster-status", "--team-id", "1", "--season-id", "1"),
         "approved"),
        (("arrears", "--as-of", "2026-12-31"), "balance_cents"),
        (("task", "overdue", "--as-of", "2026-12-31"), "(empty)"),
    ]
    for args, expected in cases:
        assert _run(seeded, *args) == 0, args
        assert expected in capsys.readouterr().out, args


def test_cli_money_flow(seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert _run(
        seeded, "payment", "record", "--received-on", "2026-08-10",
        "--amount", "25.00", "--team-id", "1",
    ) == 0
    assert "allocated" in capsys.readouterr().out
    assert _run(seeded, "fees", "late", "--as-of", "2026-12-01") == 0
    capsys.readouterr()
    assert _run(
        seeded, "--json", "team", "statement", "--team-id", "1",
        "--season-id", "1", "--as-of", "2026-12-31",
    ) == 0
    statement = json.loads(capsys.readouterr().out)
    assert statement["paid_cents"] == 2500
    assert statement["balance_cents"] == (
        statement["billed_cents"] - 2500
    )


def test_cli_discipline_and_bracket_flow(
    seeded: str, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert _run(
        seeded, "case", "report", "--offence", "dissent",
        "--reported-on", "2026-09-06", "--player-id", "1", "--team-id", "1",
    ) == 0
    assert "reported" in capsys.readouterr().out
    assert _run(seeded, "case", "charge", "--case-id", "1",
                "--hearing-on", "2026-09-10") == 0
    capsys.readouterr()
    assert _run(
        seeded, "case", "decide", "--case-id", "1",
        "--decided-on", "2026-09-10", "--fine", "50.00",
    ) == 0
    assert "matches_banned" in capsys.readouterr().out
    assert _run(seeded, "player", "banned", "--player-id", "1",
                "--on", "2026-09-12") == 0
    assert "active" in capsys.readouterr().out
    assert _run(
        seeded, "appeal", "lodge", "--case-id", "1",
        "--lodged-on", "2026-09-12", "--grounds", "mistaken identity",
    ) == 0
    capsys.readouterr()
    assert _run(seeded, "appeal", "decide", "--appeal-id", "1") == 0
    assert "suspensions_lifted" in capsys.readouterr().out
    assert _run(seeded, "suspension", "refresh",
                "--as-of", "2026-12-31") == 0
    capsys.readouterr()
    assert _run(
        seeded, "bracket", "create", "--division-id", "1",
        "--name", "Championship", "--seeds", "4",
    ) == 0
    capsys.readouterr()
    assert _run(seeded, "bracket", "seed", "--bracket-id", "1",
                "--as-of", "2026-09-30") == 0
    assert "seeded" in capsys.readouterr().out
    assert _run(seeded, "bracket", "show", "--bracket-id", "1") == 0
    assert "semi-final" in capsys.readouterr().out


def test_cli_operations_flow(
    seeded: str, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert _run(
        seeded, "communication", "add", "--audience", "all-teams",
        "--subject", "Season start", "--body", "Fixtures published",
    ) == 0
    capsys.readouterr()
    assert _run(seeded, "communication", "send",
                "--communication-id", "1", "--sent-on", "2026-08-25") == 0
    sent = capsys.readouterr().out
    assert "sent" in sent and "4" in sent
    assert _run(
        seeded, "clearance", "record", "--player-id", "1",
        "--cleared-on", "2026-08-01", "--expires-on", "2027-08-01",
    ) == 0
    assert "valid" in capsys.readouterr().out
    assert _run(
        seeded, "document", "add", "--owner-type", "league",
        "--owner-id", "1", "--title", "Insurance",
        "--expires-on", "2026-09-20",
    ) == 0
    capsys.readouterr()
    assert _run(seeded, "document", "refresh",
                "--as-of", "2026-09-01") == 0
    assert "expiring" in capsys.readouterr().out
    assert _run(
        seeded, "transfer", "request", "--player-id", "1",
        "--to-team-id", "2", "--requested-on", "2026-10-01",
    ) == 0
    capsys.readouterr()
    assert _run(seeded, "transfer", "decide", "--transfer-id", "1",
                "--effective-on", "2026-10-05") == 0
    assert "completed" in capsys.readouterr().out


def test_metrics_serve_through_cli_run(
    db: str, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """metrics serve via cli.run: payload is computed per request from a
    fresh store, and Ctrl-C stops cleanly with exit 0."""
    from seasonline import cli as cli_module

    captured: dict[str, object] = {}

    class FakeServer:
        server_address = ("127.0.0.1", 9464)

        def serve_forever(self) -> None:
            payload_fn = captured["payload_fn"]
            captured["first"] = payload_fn()  # type: ignore[operator]
            captured["second"] = payload_fn()  # type: ignore[operator]
            raise KeyboardInterrupt

        def shutdown(self) -> None:
            captured["shutdown"] = True

    def fake_serve(payload_fn: object, *, host: object = None,
                   port: object = None) -> FakeServer:
        captured.update(payload_fn=payload_fn, host=host, port=port)
        return FakeServer()

    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    capsys.readouterr()
    monkeypatch.setattr(cli_module.observability, "serve_metrics", fake_serve)
    assert _run(db, "metrics", "serve", "--port", "9464") == 0
    out = capsys.readouterr().out
    assert "serving /healthz and /metrics" in out and "stopped" in out
    assert captured["port"] == 9464
    first = captured["first"]
    assert isinstance(first, dict) and first["status"] == "ok"
    assert first["entities"]["team"] == 4 and first["entities"]["fixture"] >= 6
    assert captured["second"] == first and captured["shutdown"] is True


def test_integrity_reconcile_verb_reports_then_repairs(
        db: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    capsys.readouterr()
    assert _run(db, "integrity", "reconcile", role="operator") == 1
    capsys.readouterr()
    assert _run(db, "--json", "integrity", "reconcile") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["drift_rows"] > 0 and report["by_entity"]["venue"] == 1
    assert _run(db, "--json", "integrity", "reconcile", "--repair") == 0
    repaired = json.loads(capsys.readouterr().out)
    assert repaired["repaired"] == report["drift_rows"]
    assert repaired["remaining_drift"] == 0
    assert _run(db, "--json", "integrity", "reconcile") == 0
    assert json.loads(capsys.readouterr().out)["drift_rows"] == 0
