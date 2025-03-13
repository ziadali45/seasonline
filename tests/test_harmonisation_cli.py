"""Harmonisation verbs on the seeded demo season."""

import pytest

from tests.factories import cli_json as _payload
from tests.factories import cli_run

SEASON_AS_OF_ARGS = ("--season-id", "1", "--as-of", "2026-09-01")


def test_harmonisation_verbs_on_seeded_demo(demo_db: str,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    clash_board = _payload(capsys, demo_db, "season", "calendar-clashes",
                           *SEASON_AS_OF_ARGS)
    assert clash_board["fixtures"] >= 1
    assert clash_board["clashes"] == len(clash_board["lines"])
    protected_board = _payload(capsys, demo_db, "season", "protected-dates",
        *SEASON_AS_OF_ARGS,
        "--protected-starts-on", "2026-12-24", "--protected-ends-on", "2026-12-26",
        "--protected-label", "festive break", "--buffer-days", "1")
    assert protected_board["label"] == "festive break"
    assert protected_board["checked"] >= 1
    density_board = _payload(capsys, demo_db, "season", "calendar-density",
                             *SEASON_AS_OF_ARGS)
    assert density_board["clubs"] == len(density_board["lines"]) >= 1
    free_board = _payload(capsys, demo_db, "season", "free-dates", "--season-id", "1",
                          "--from-on", "2026-09-01", "--to-on", "2026-11-30")
    assert free_board["free_dates"] == len(free_board["lines"])
    assert all(row["clearance_days"] > 2 for row in free_board["lines"])
    phase_board = _payload(capsys, demo_db, "season", "phase-overlap",
                           *SEASON_AS_OF_ARGS)
    assert phase_board["competitions"] == len(phase_board["lines"]) >= 1
    assert cli_run(demo_db, "season", "postponement-displacement",
                   *SEASON_AS_OF_ARGS) == 1
    assert "displacement_no_postponed" in capsys.readouterr().err


def test_welfare_verbs_on_seeded_demo(demo_db: str,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    for welfare_verb, welfare_code in (
            ("player-load", "welfare_no_locked_sheets"),
            ("player-congestion", "welfare_no_locked_sheets"),
            ("player-rest", "welfare_no_locked_sheets"),
            ("youth-load", "welfare_no_locked_sheets")):
        assert cli_run(demo_db, "season", welfare_verb, *SEASON_AS_OF_ARGS) == 1
        assert welfare_code in capsys.readouterr().err
    return_board = _payload(capsys, demo_db, "season", "return-readiness",
                            *SEASON_AS_OF_ARGS)
    assert return_board["players"] == return_board["ready"] + return_board["blocked"]
    rotation_board = _payload(capsys, demo_db, "team", "rotation-depth",
                              "--team-id", "1", "--season-id", "1",
                              "--as-of", "2026-09-01")
    assert rotation_board["registered"] >= 1
    assert rotation_board["verdict"] in ("thin", "stretched", "deep", "no_sheets")
