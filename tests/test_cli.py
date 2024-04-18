from pathlib import Path

import pytest

from seasonline.cli import run
from tests.factories import cli_fails as _fails
from tests.factories import cli_json as _json
from tests.factories import cli_ok as _ok
from tests.factories import cli_run as _run


@pytest.fixture()
def db(tmp_path: Path) -> str:
    return str(tmp_path / "cli.db")


@pytest.fixture()
def seeded(db: str) -> str:
    assert _run(db, "init") == 0
    assert _run(db, "seed-demo") == 0
    return db


def test_standings_flow_on_seeded_demo( seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    payload = _json(capsys, seeded, "standings",
                             "--division-id", "1", "--as-of", "2026-09-30")
    rows = payload if isinstance(payload, list) else payload["rows"]
    assert rows[0]["team"] == "Eastvale Rovers"
    assert rows[0]["points"] == 3


def test_role_gate_refuses_operator_admin_verb(
        db: str, capsys: pytest.CaptureFixture[str]) -> None:
    _ok(capsys, db, "init")
    err = _fails(capsys, db, 1, "seed-demo", role="operator")
    assert "role" in err.lower()


def test_blank_actor_is_input_error(db: str) -> None:
    assert run(["--db", db, "--actor", "  ", "health"]) == 2


def test_generic_entity_crud(db: str, capsys: pytest.CaptureFixture[str]) -> None:
    _ok(capsys, db, "init")
    _ok(capsys, db, "league", "add", "--name", "City League",
        "--code", "CL", "--sport", "football")
    payload = _json(capsys, db, "league", "list")
    rows = payload if isinstance(payload, list) else payload["rows"]
    assert [row["code"] for row in rows] == ["CL"]
    assert "City League" in _ok(capsys, db, "league", "show", "1")


def test_unknown_field_value_refused(seeded: str) -> None:
    # Fractional cents are refused at parse time, never rounded.
    assert _run(seeded, "payment", "record", "--received-on", "2026-08-10",
                "--amount", "10.005", "--team-id", "1") == 2


def test_commands_health_audit_report( seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    commands = _ok(capsys, seeded, "commands")
    assert "booking request" in commands
    assert "standings" in commands
    health = _json(capsys, seeded, "health")
    assert health["status"] == "ok"
    assert health["entities"]["team"] == 4
    audit_out = _ok(capsys, seeded, "audit", "verify")
    assert "ok" in audit_out and "yes" in audit_out
    _ok(capsys, seeded, "integrity", "check")
    assert "fixtures-by-round" in _ok(capsys, seeded, "report", "list")
    report = _ok(capsys, seeded, "report", "run", "--name",
                 "fixtures-by-round", "--division-id", "1")
    assert "Eastvale Rovers" in report


def test_domain_refusal_exit_one_and_booking_verb(
        seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    # Pitch 1 hosts a fixture 2026-09-05 15:00; overlapping booking refuses.
    err = _fails(capsys, seeded, 1, "booking", "request", "--venue-id", "1",
                 "--booked-on", "2026-09-05", "--starts-at", "16:00",
                 "--ends-at", "18:00", "--pitch", "1")
    assert "booking_conflict" in err
    booked = _ok(capsys, seeded, "booking", "request", "--venue-id", "1",
                 "--booked-on", "2026-09-06", "--starts-at", "10:00",
                 "--ends-at", "12:00", "--pitch", "1", "--purpose", "training")
    assert "requested" in booked


def test_cli_read_verbs_on_demo( seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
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
        assert expected in _ok(capsys, seeded, *args), args


def test_cli_money_flow(seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    paid = _ok(capsys, seeded, "payment", "record",
               "--received-on", "2026-08-10", "--amount", "25.00",
               "--team-id", "1")
    assert "allocated" in paid
    _ok(capsys, seeded, "fees", "late", "--as-of", "2026-12-01")
    statement = _json(capsys, seeded, "team", "statement",
                               "--team-id", "1", "--season-id", "1",
                               "--as-of", "2026-12-31")
    assert statement["paid_cents"] == 2500
    assert statement["balance_cents"] == statement["billed_cents"] - 2500


def test_cli_discipline_and_bracket_flow( seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    reported = _ok(capsys, seeded, "case", "report", "--offence", "dissent",
                   "--reported-on", "2026-09-06", "--player-id", "1",
                   "--team-id", "1")
    assert "reported" in reported
    _ok(capsys, seeded, "case", "charge", "--case-id", "1",
        "--hearing-on", "2026-09-10")
    decided = _ok(capsys, seeded, "case", "decide", "--case-id", "1",
                  "--decided-on", "2026-09-10", "--fine", "50.00")
    assert "matches_banned" in decided
    banned = _ok(capsys, seeded, "player", "banned", "--player-id", "1",
                 "--on", "2026-09-12")
    assert "active" in banned
    _ok(capsys, seeded, "appeal", "lodge", "--case-id", "1",
        "--lodged-on", "2026-09-12", "--grounds", "mistaken identity")
    appeal = _ok(capsys, seeded, "appeal", "decide", "--appeal-id", "1")
    assert "suspensions_lifted" in appeal
    _ok(capsys, seeded, "suspension", "refresh", "--as-of", "2026-12-31")
    _ok(capsys, seeded, "bracket", "create", "--division-id", "1",
        "--name", "Championship", "--seeds", "4")
    seeded_bracket = _ok(capsys, seeded, "bracket", "seed",
                         "--bracket-id", "1", "--as-of", "2026-09-30")
    assert "seeded" in seeded_bracket
    shown = _ok(capsys, seeded, "bracket", "show", "--bracket-id", "1")
    assert "semi-final" in shown


def test_cli_operations_flow( seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    _ok(capsys, seeded, "communication", "add", "--audience", "all-teams",
        "--subject", "Season start", "--body", "Fixtures published")
    sent = _ok(capsys, seeded, "communication", "send",
               "--communication-id", "1", "--sent-on", "2026-08-25")
    assert "sent" in sent and "4" in sent
    cleared = _ok(capsys, seeded, "clearance", "record", "--player-id", "1",
                  "--cleared-on", "2026-08-01", "--expires-on", "2027-08-01")
    assert "valid" in cleared
    _ok(capsys, seeded, "document", "add", "--owner-type", "league",
        "--owner-id", "1", "--title", "Insurance",
        "--expires-on", "2026-09-20")
    refreshed = _ok(capsys, seeded, "document", "refresh",
                    "--as-of", "2026-09-01")
    assert "expiring" in refreshed
    _ok(capsys, seeded, "transfer", "request", "--player-id", "1",
        "--to-team-id", "2", "--requested-on", "2026-10-01")
    moved = _ok(capsys, seeded, "transfer", "decide", "--transfer-id", "1",
                "--effective-on", "2026-10-05")
    assert "completed" in moved


def test_metrics_serve_through_cli_run(
    seeded: str, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,) -> None:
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

    monkeypatch.setattr(cli_module.observability, "serve_metrics", fake_serve)
    out = _ok(capsys, seeded, "metrics", "serve", "--port", "9464")
    assert "serving /healthz and /metrics" in out and "stopped" in out
    assert captured["port"] == 9464
    first = captured["first"]
    assert isinstance(first, dict) and first["status"] == "ok"
    assert first["entities"]["team"] == 4 and first["entities"]["fixture"] >= 6
    assert captured["second"] == first and captured["shutdown"] is True


def test_integrity_reconcile_verb_reports_then_repairs(
        seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    _fails(capsys, seeded, 1, "integrity", "reconcile", role="operator")
    report = _json(capsys, seeded, "integrity",
                            "reconcile")
    assert report["drift_rows"] > 0 and report["by_entity"]["venue"] == 1
    repaired = _json(capsys, seeded, "integrity",
                              "reconcile", "--repair")
    assert repaired["repaired"] == report["drift_rows"]
    assert repaired["remaining_drift"] == 0
    final = _json(capsys, seeded, "integrity",
                           "reconcile")
    assert final["drift_rows"] == 0


def test_engine_verbs_on_demo(seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    projection = _json(capsys, seeded, "division",
                                "projection", "--division-id", "1",
                                "--as-of", "2026-09-30", "--top-n", "1")
    assert projection["fixtures_remaining"] == 4
    assert projection["teams"][0]["team"] == "Eastvale Rovers"
    assert projection["teams"][0]["magic_number"] == 5
    tariff = _json(capsys, seeded, "case", "tariff",
                            "--offence", "violent-conduct",
                            "--prior-count", "1")
    assert tariff["adjusted"]["fine_cents"] == 22500
    tie = _json(capsys, seeded, "bracket", "aggregate",
                         "--team-a", "Alpha", "--team-b", "Beta",
                         "--first-leg-a-goals", "1",
                         "--first-leg-b-goals", "0",
                         "--second-leg-a-goals", "1",
                         "--second-leg-b-goals", "2")
    assert (tie["winner"], tie["decided_by"]) == ("Alpha", "away_goals")
    plan = _json(capsys, seeded, "invoice",
                          "instalment-plan", "--invoice-id", "1",
                          "--count", "4", "--first-due", "2026-09-15",
                          "--first-uplift", "50.00")
    assert plan["total_cents"] == 50000
    assert plan["instalments"][0]["amount_cents"] == 17500
    err = _fails(capsys, seeded, 2, "case", "tariff",
                 "--offence", "time-wasting")
    assert "unknown_offence" in err


def test_season_phase_advance_archive_verbs(
        seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    payload = _json(capsys, seeded, "season", "phase",
                             "--season-id", "1", "--as-of", "2026-09-06")
    assert payload["phase"] == "play"
    err = _fails(capsys, seeded, 1, "season", "advance", "--season-id", "1",
                 "--as-of", "2026-09-06", "--target", "archive")
    assert "season_phase_skip" in err
    err = _fails(capsys, seeded, 1, "season", "archive", "--season-id", "1",
                 "--as-of", "2026-09-06")
    assert "season_phase_skip" in err


def test_calendar_plan_verb_certifies_mirror(
        seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    payload = _json(capsys, seeded, "division", "calendar-plan",
                    "--division-id", "1", "--first-round-on", "2026-10-03",
                    "--kickoff-at", "15:00")
    assert payload["fixtures"] == 12
    assert payload["rounds"] == 6
    assert payload["meetings_per_pairing"] == [2]
    assert payload["mirror_errors"] == []
    assert payload["conflicted_rows"] == 0
    assert set(payload["home_counts"].values()) == {3}
    first, mirror = payload["rows"][0], payload["rows"][6]
    assert mirror["leg"] == 2
    assert mirror["home_team"] == first["away_team"]
    assert mirror["away_team"] == first["home_team"]


def test_officials_plan_and_eligibility_verbs(
        seeded: str, capsys: pytest.CaptureFixture[str]) -> None:
    payload = _json(capsys, seeded, "fixture", "officials-plan",
                    "--fixture-id", "3")
    referee = payload["roles"]["referee"]
    assert referee["required_level"] == 5
    assert [row["name"] for row in referee["candidates"]] == ["Demo Referee"]
    assert payload["roles"]["assistant-1"]["required_level"] == 4
    verdict = _json(capsys, seeded, "official", "eligibility",
                    "--fixture-id", "3", "--official-id", "1",
                    "--assignment-role", "referee")
    assert verdict["eligible"] is True
    assert verdict["conflicts"] == []

    payload = _json(capsys, seeded, "venue", "availability",
                    "--venue-id", "1", "--on", "2026-09-12",
                    "--kickoff-at", "15:00")
    assert payload["venue_id"] == 1
    assert payload["available"] is False
    assert payload["blockers"] == [
        "pitch 1 hosts Southport Athletic v Eastvale Rovers at 15:00"]
    timeline = _json(capsys, seeded, "season", "timeline",
                     "--season-id", "1")
    assert timeline["phase"] == "play"
    moves = [event for event in timeline["events"]
             if event["action"] == "transition"]
    assert [(move["from_phase"], move["phase"]) for move in moves] == [
        ("registration", "fixtures"), ("fixtures", "play")]
    assert all(move["actor"] == "secretary" for move in moves)

    payload = _json(capsys, seeded, "fixture", "reschedule-plan",
                    "--fixture-id", "3", "--scheduled-on", "2026-09-20",
                    "--kickoff-at", "15:00")
    assert payload["fixture_id"] == 3
    assert payload["feasible"] is False
    assert len(payload["blockers"]) == 2
    assert all("rest day" in blocker for blocker in payload["blockers"])
    assert payload["notify_team_ids"] == [1, 2, 3, 4]
    assert payload["notify_venue_ids"] == [1]
    assert [row["fixture_id"] for row in payload["affected"]] == [5, 6]

    fixtures = _json(capsys, seeded, "fixture", "list")
    rows = fixtures if isinstance(fixtures, list) else fixtures["rows"]
    fixture = next(row for row in rows if row["status"] == "scheduled")
    team_id = int(fixture["home_team_id"])
    base = (team_id - 1) * 6
    starters = ",".join(str(base + index) for index in range(1, 6))
    sheet = _json(capsys, seeded, "team-sheet", "submit",
                  "--fixture-id", str(fixture["id"]),
                  "--team-id", str(team_id), "--starters", starters,
                  "--submitted-on", "2026-09-11",
                  "--substitutes", str(base + 6),
                  "--captain-player-id", str(base + 1))
    assert sheet["status"] == "submitted"
    verdict = _json(capsys, seeded, "fixture", "lineup-check",
                    "--fixture-id", str(fixture["id"]),
                    "--team-id", str(team_id))
    assert verdict["ok"] is False
    assert {blocker["code"] for blocker in verdict["blockers"]} == {
        "clearance_not_valid"}
    err = _fails(capsys, seeded, 1, "team-sheet", "lock",
                 "--sheet-id", str(sheet["id"]))
    assert "sheet_lineup_ineligible" in err
    err = _fails(capsys, seeded, 1, "fixture", "substitution",
                 "--fixture-id", str(fixture["id"]),
                 "--team-id", str(team_id),
                 "--off-player-id", str(base + 1),
                 "--on-player-id", str(base + 6), "--minute", "60")
    assert "fixture_not_in_play" in err
    withdrawn = _json(capsys, seeded, "team-sheet", "withdraw",
                      "--sheet-id", str(sheet["id"]),
                      "--reason", "wrong captain named")
    assert withdrawn["status"] == "withdrawn"
    incident = _json(capsys, seeded, "incident", "report",
                     "--fixture-id", str(fixture["id"]),
                     "--severity", "serious",
                     "--description", "Floodlight failure",
                     "--reported-by", "Match delegate",
                     "--occurred-on", "2026-09-12",
                     "--reported-at", "2026-09-12T16:40:00")
    assert incident["effective_severity"] == "high"
    assert incident["acknowledge_by"] == "2026-09-12T17:40:00"
    confirmation = _json(capsys, seeded, "result", "confirmation",
                         "--result-id", "1", "--as-of", "2026-09-13")
    assert confirmation["state"] == "confirmation_overdue"
    corrected = _json(capsys, seeded, "result", "correct",
                      "--result-id", "1", "--home-score", "2",
                      "--away-score", "2", "--corrected-on", "2026-09-10",
                      "--reason", "referee report amended")
    assert (corrected["home_score"], corrected["away_score"]) == (2, 2)
