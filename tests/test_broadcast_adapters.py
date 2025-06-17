"""Live media boards over a seeded season."""

from seasonline.broadcast_adapters import (
    season_broadcast_slots,
    season_featured_fixtures,
    season_kickoff_windows,
    season_media_blackout,
)
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, board_lines, make_fixture, refused


def _media_season(repo: Repository, setup: dict) -> int:
    """Two overlapping fixtures at a floodlit 1,000-capacity venue."""
    repo.update("venue", int(setup["venue"]["id"]),
                {"capacity": 1000, "floodlights": True}, actor=ACTOR, at=AT)
    make_fixture(repo, setup, kickoff_at="18:00")
    make_fixture(repo, setup, kickoff_at="18:30", pitch=2,
                 home_team_id=int(setup["teams"][2]["id"]),
                 away_team_id=int(setup["teams"][3]["id"]))
    return int(setup["season"]["id"])


def test_media_boards_over_seeded_season(repo: Repository, setup4: dict) -> None:
    media_season = _media_season(repo, setup4)
    slot_board = season_broadcast_slots(repo, media_season, as_of="2026-09-01")
    assert slot_board["slots"] == 1
    assert board_lines(slot_board)[0]["starts_at"] == "18:00"
    win_board = season_kickoff_windows(repo, media_season, as_of="2026-09-01")
    assert win_board["breaches"] == 0 and win_board["off_prime"] == 0
    black_board = season_media_blackout(repo, media_season, as_of="2026-09-01",
                                        blackout_on="2026-09-05",
                                        blackout_start_minutes=1020,
                                        blackout_end_minutes=1140)
    assert black_board["intrusions"] == 2
    feat_board = season_featured_fixtures(repo, media_season, as_of="2026-09-01")
    assert feat_board["ready"] == 2
    assert board_lines(feat_board)[0]["capacity"] == 1000


def test_media_boards_refuse_empty_season(repo: Repository, setup: dict) -> None:
    with refused("broadcast_slots_no_fixtures"):
        season_broadcast_slots(repo, int(setup["season"]["id"]), as_of="2026-09-01")


def test_media_displacement_evening_balance_boards(repo: Repository,
                                                   setup4: dict) -> None:
    from seasonline.broadcast_adapters import (
        season_broadcast_displacement,
        season_evening_floodlights,
        season_slot_balance,
    )

    media_season = _media_season(repo, setup4)
    disp_board = season_broadcast_displacement(repo, media_season, as_of="2026-09-01")
    assert disp_board["moved"] == 0 and board_lines(disp_board) == []
    eve_board = season_evening_floodlights(repo, media_season, as_of="2026-09-01")
    assert eve_board["fixtures"] == 2 and eve_board["blocked"] == 0
    bal_board = season_slot_balance(repo, media_season, as_of="2026-09-01")
    assert bal_board["clubs"] == 4 and bal_board["prime_heavy"] == 4
    assert board_lines(bal_board)[0]["prime_share_basis_points"] == 10000


def test_media_board_refusal_codes(repo: Repository, setup: dict) -> None:
    from seasonline.broadcast_adapters import (
        season_broadcast_displacement,
        season_evening_floodlights,
        season_featured_fixtures,
        season_kickoff_windows,
        season_media_blackout,
        season_slot_balance,
    )

    media_season = int(setup["season"]["id"])
    with refused("kickoff_windows_no_fixtures"):
        season_kickoff_windows(repo, media_season, as_of="2026-09-01")
    with refused("media_blackout_no_fixtures"):
        season_media_blackout(repo, media_season, as_of="2026-09-01",
                              blackout_on="2026-09-05")
    with refused("featured_no_fixtures"):
        season_featured_fixtures(repo, media_season, as_of="2026-09-01")
    with refused("broadcast_displacement_no_fixtures"):
        season_broadcast_displacement(repo, media_season, as_of="2026-09-01")
    with refused("evening_floodlights_no_fixtures"):
        season_evening_floodlights(repo, media_season, as_of="2026-09-01")
    with refused("slot_balance_no_fixtures"):
        season_slot_balance(repo, media_season, as_of="2026-09-01")


def test_featured_stakes_read_earned_points(repo: Repository, setup4: dict) -> None:
    from tests.factories import record_result

    media_season = _media_season(repo, setup4)
    media_rows = repo.list_rows("fixture")
    record_result(repo, media_rows[0], 3, 0, recorded_on="2026-09-05")
    feat_board = season_featured_fixtures(repo, media_season, as_of="2026-09-06")
    feat_lines = board_lines(feat_board)
    assert feat_lines[0]["stakes_points"] >= feat_lines[-1]["stakes_points"]
    assert all(row["verdict"] in ("ready", "blocked") for row in feat_lines)
