"""Awards verbs on the seeded demo season."""

import pytest

from tests.factories import SEASON_AS_OF_ARGS, cli_json, cli_run


def test_awards_verbs_on_seeded_demo(demo_db: str,
                                     capsys: pytest.CaptureFixture[str]) -> None:
    shortlist_board = cli_json(capsys, demo_db, "season", "award-shortlist",
                               *SEASON_AS_OF_ARGS)
    assert shortlist_board["nominees"] == 0 and shortlist_board["lines"] == []
    turnout_board = cli_json(capsys, demo_db, "season", "award-turnout",
                             *SEASON_AS_OF_ARGS, "--opens-on", "2026-08-25",
                             "--closes-on", "2026-09-07",
                             "--eligible-voters", "40", "--ballots-cast", "24")
    assert turnout_board["turnout_basis_points"] == 6000
    assert turnout_board["ballots_basis"] == "declared_not_stored"
    tally_board = cli_json(capsys, demo_db, "season", "award-tally",
                           *SEASON_AS_OF_ARGS, "--votes",
                           "Alex Star:4,2,1;Ben Bench:5,1,2")
    assert tally_board["winners"] == 1 and tally_board["nominees"] == 2
    readiness_board = cli_json(capsys, demo_db, "season", "awards-readiness",
                               *SEASON_AS_OF_ARGS)
    assert readiness_board["awards"] == 0
    assert readiness_board["verdict"] == "blocked"
    honours_board = cli_json(capsys, demo_db, "season", "honours-audit",
                             *SEASON_AS_OF_ARGS)
    assert honours_board["placements"] == 0 and honours_board["lines"] == []


def test_award_tally_refuses_bad_votes(demo_db: str,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_run(demo_db, "season", "award-tally", *SEASON_AS_OF_ARGS,
                   "--votes", "Alex Star:four") == 2
    assert "vote_tally_format" in capsys.readouterr().err
