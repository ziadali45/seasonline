"""Harmonisation verbs on the seeded demo season."""

import pytest

from tests.factories import cli_json as _payload
from tests.factories import cli_run


def test_harmonisation_verbs_on_seeded_demo(demo_db: str,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    clash_board = _payload(capsys, demo_db, "season", "calendar-clashes",
                           "--season-id", "1", "--as-of", "2026-09-01")
    assert clash_board["fixtures"] >= 1
    assert clash_board["clashes"] == len(clash_board["lines"])
    protected_board = _payload(capsys, demo_db, "season", "protected-dates",
        "--season-id", "1", "--as-of", "2026-09-01",
        "--protected-starts-on", "2026-12-24", "--protected-ends-on", "2026-12-26",
        "--protected-label", "festive break", "--buffer-days", "1")
    assert protected_board["label"] == "festive break"
    assert protected_board["checked"] >= 1
    density_board = _payload(capsys, demo_db, "season", "calendar-density",
                             "--season-id", "1", "--as-of", "2026-09-01")
    assert density_board["clubs"] == len(density_board["lines"]) >= 1
    free_board = _payload(capsys, demo_db, "season", "free-dates", "--season-id", "1",
                          "--from-on", "2026-09-01", "--to-on", "2026-11-30")
    assert free_board["free_dates"] == len(free_board["lines"])
    assert all(row["clearance_days"] > 2 for row in free_board["lines"])
    phase_board = _payload(capsys, demo_db, "season", "phase-overlap",
                           "--season-id", "1", "--as-of", "2026-09-01")
    assert phase_board["competitions"] == len(phase_board["lines"]) >= 1
    assert cli_run(demo_db, "season", "postponement-displacement",
                   "--season-id", "1", "--as-of", "2026-09-01") == 1
    assert "displacement_no_postponed" in capsys.readouterr().err
