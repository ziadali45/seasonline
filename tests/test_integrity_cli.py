"""Integrity verbs on the seeded demo season."""

import pytest

from tests.factories import SEASON_AS_OF_ARGS, cli_json, cli_run


def test_integrity_verbs_on_seeded_demo(demo_db: str,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    pattern_board = cli_json(capsys, demo_db, "season", "result-patterns",
                             *SEASON_AS_OF_ARGS)
    assert pattern_board["fixtures"] == 0 and pattern_board["flagged"] == 0
    pairing_board = cli_json(capsys, demo_db, "season", "official-pairings",
                             *SEASON_AS_OF_ARGS)
    assert pairing_board["pairings"] == 0 and pairing_board["lines"] == []
    discipline_board = cli_json(capsys, demo_db, "season", "discipline-anomalies",
                                *SEASON_AS_OF_ARGS)
    assert discipline_board["clubs"] == 4 and discipline_board["flagged_clubs"] == 0
    movement_board = cli_json(capsys, demo_db, "season", "movement-patterns",
                              *SEASON_AS_OF_ARGS)
    assert movement_board["clubs"] == 0 and movement_board["flagged"] == 0
    conflict_board = cli_json(capsys, demo_db, "season", "conflict-register",
                              *SEASON_AS_OF_ARGS, "--declared-declarations", "1")
    assert conflict_board["officials"] == 1
    assert conflict_board["coverage_verdict"] == "complete"
    triage_board = cli_json(capsys, demo_db, "season", "integrity-triage",
                            *SEASON_AS_OF_ARGS)
    assert triage_board["items"] == 0 and triage_board["lines"] == []


def test_result_patterns_refuse_bad_threshold(demo_db: str,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_run(demo_db, "season", "result-patterns", *SEASON_AS_OF_ARGS,
                   "--blowout-margin", "21") == 2
    assert "watch_blowout_margin" in capsys.readouterr().err
