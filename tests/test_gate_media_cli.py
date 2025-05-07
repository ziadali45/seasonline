"""Gate and broadcast verbs on the seeded demo season."""

import pytest

from tests.factories import SEASON_AS_OF_ARGS, cli_json, cli_run


def test_gate_verbs_on_seeded_demo(demo_db: str,
                                   capsys: pytest.CaptureFixture[str]) -> None:
    cap_board = cli_json(capsys, demo_db, "season", "gate-capacity",
                         *SEASON_AS_OF_ARGS)
    assert cap_board["fixtures"] == 2 and cap_board["gate_cents"] == 500000
    assert cap_board["unmeasured"] == 2 and cap_board["over_capacity"] == 0
    mix_board = cli_json(capsys, demo_db, "season", "ticket-mix", *SEASON_AS_OF_ARGS)
    assert mix_board["gate_cents"] == 480000 and mix_board["complimentary"] == 50
    split_board = cli_json(capsys, demo_db, "season", "gate-split",
                           *SEASON_AS_OF_ARGS)
    assert split_board["home_cents"] == 300000
    assert split_board["away_cents"] == 150000 and split_board["levy_cents"] == 50000
    comp_board = cli_json(capsys, demo_db, "season", "complimentary-audit",
                          *SEASON_AS_OF_ARGS)
    assert comp_board["over_cap"] == 0 and comp_board["excess_seats"] == 0
    turn_board = cli_json(capsys, demo_db, "season", "turnstile-variance",
                          *SEASON_AS_OF_ARGS)
    assert turn_board["fixtures"] == 2 and turn_board["shortfalls"] == 0
    conc_board = cli_json(capsys, demo_db, "season", "gate-concentration",
                          *SEASON_AS_OF_ARGS)
    assert conc_board["gate_cents"] == 500000 and conc_board["clubs"] == 2
    fcst_board = cli_json(capsys, demo_db, "season", "gate-forecast",
                          *SEASON_AS_OF_ARGS)
    assert fcst_board["thin_evidence"] == 1 and fcst_board["forecast_cents"] == 0


def test_broadcast_verbs_on_seeded_demo(demo_db: str,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    slot_board = cli_json(capsys, demo_db, "season", "broadcast-slots",
                          *SEASON_AS_OF_ARGS)
    assert slot_board["slots"] == len(slot_board["lines"]) >= 1
    win_board = cli_json(capsys, demo_db, "season", "kickoff-windows",
                         *SEASON_AS_OF_ARGS)
    assert win_board["breaches"] == 0 and win_board["off_prime"] >= 1
    black_board = cli_json(capsys, demo_db, "season", "media-blackout",
                           *SEASON_AS_OF_ARGS, "--blackout-on", "2026-09-05")
    assert black_board["intrusions"] == len(black_board["lines"])
    feat_board = cli_json(capsys, demo_db, "season", "featured-fixtures",
                          *SEASON_AS_OF_ARGS)
    assert feat_board["ready"] == 0 and feat_board["fixtures"] >= 1
    disp_board = cli_json(capsys, demo_db, "season", "broadcast-displacement",
                          *SEASON_AS_OF_ARGS)
    assert disp_board["moved"] == 0 and disp_board["lines"] == []
    eve_board = cli_json(capsys, demo_db, "season", "evening-floodlights",
                         *SEASON_AS_OF_ARGS)
    assert eve_board["fixtures"] == 0 and eve_board["blocked"] == 0
    bal_board = cli_json(capsys, demo_db, "season", "slot-balance",
                         *SEASON_AS_OF_ARGS)
    assert bal_board["clubs"] >= 4 and bal_board["prime_heavy"] == 0
    assert bal_board["prime_starved"] == bal_board["clubs"]


def test_gate_split_refuses_unowned_remainder(demo_db: str,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_run(demo_db, "season", "gate-split", *SEASON_AS_OF_ARGS,
                   "--home-bp", "6000", "--away-bp", "3000",
                   "--levy-bp", "500") == 2
    assert "gate_split_shares" in capsys.readouterr().err
