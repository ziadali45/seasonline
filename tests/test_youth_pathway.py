"""Youth pathway engine: cutoffs, ageing out, delayed eligibility."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.youth_pathway import (
    PathwayPlayer,
    cutoff_birth_window,
    pathway_board,
    turns_on,
)
from tests.factories import assert_refusals

CUTOFF = date(2026, 9, 1)
PATH_START = date(2026, 9, 5)
END = date(2027, 5, 29)


def _squad() -> list[PathwayPlayer]:
    pathway_squad: list[PathwayPlayer] = [
        PathwayPlayer(1, "In Band", date(2013, 9, 1)),
        PathwayPlayer(2, "Ages Out", date(2012, 11, 20)),
        PathwayPlayer(3, "Too Old", date(2012, 9, 1)),
        PathwayPlayer(4, "Too Young", date(2014, 12, 10)),
        PathwayPlayer(5, "Turns Twelve", date(2014, 9, 1)),
    ]
    return pathway_squad


def _board(**overrides: object) -> object:
    kwargs = {"cutoff_on": CUTOFF, "season_start": PATH_START, "season_end": END,
              "min_age": 12, "max_age": 13, **overrides}
    return pathway_board(_squad(), **kwargs)  # type: ignore[arg-type]


def test_pathway_board_exact_categories_and_spans() -> None:
    board = _board()
    assert (board.board_earliest_born, board.board_latest_born) == (
        date(2012, 9, 2), date(2014, 9, 1))
    assert (board.board_in_band, board.board_ages_out_mid_season,
            board.board_too_old, board.board_too_young) == (2, 1, 1, 1)
    assert board.board_eligible_basis_points == 6000
    by_name = {line.line_name: line for line in board.board_lines}
    ages_out = by_name["Ages Out"]
    assert ages_out.line_category == "ages_out_mid_season"
    assert ages_out.line_age_at_cutoff == 13
    assert ages_out.line_ages_out_on == date(2026, 11, 20)
    assert ages_out.line_eligible_until == date(2026, 11, 19)
    assert ages_out.line_days_eligible == 76
    assert ages_out.line_next_band_max_age == 15
    too_old = by_name["Too Old"]
    assert too_old.line_category == "too_old_at_cutoff"
    assert (too_old.line_eligible_from, too_old.line_days_eligible) == (None, 0)
    too_young = by_name["Too Young"]
    assert too_young.line_category == "too_young_at_cutoff"
    assert too_young.line_eligible_from == date(2026, 12, 10)
    assert too_young.line_eligible_until == END
    assert by_name["Turns Twelve"].line_category == "in_band"
    assert [line.line_born for line in board.board_lines] == sorted(
        line.line_born for line in board.board_lines)


def test_cutoff_window_and_leap_birthdays() -> None:
    window = cutoff_birth_window(CUTOFF, min_age=12, max_age=13)
    assert window[1] - window[0] == timedelta(days=729)
    assert turns_on(date(2012, 2, 29), 14) == date(2026, 3, 1)
    assert turns_on(date(2012, 2, 29), 16) == date(2028, 2, 29)
    leap_board = pathway_board(
        [PathwayPlayer(9, "Leap", date(2012, 2, 29))], cutoff_on=CUTOFF,
        season_start=PATH_START, season_end=END, min_age=12, max_age=13)
    assert leap_board.board_lines[0].line_category == "too_old_at_cutoff"


def test_pathway_graduation_past_youth_ceiling() -> None:
    pathway_board = _board(min_age=16, max_age=17, youth_ceiling_age=18)
    assert {line.line_next_band_max_age for line in pathway_board.board_lines} == {None}


def _judge(players: list[PathwayPlayer]) -> object:
    return pathway_board(players, cutoff_on=CUTOFF, season_start=PATH_START,
                         season_end=END, min_age=12, max_age=13)


def test_pathway_refusals() -> None:
    cases = (
        ("pathway_min_age", lambda: cutoff_birth_window(
            CUTOFF, min_age=3, max_age=13)),
        ("pathway_max_age", lambda: cutoff_birth_window(
            CUTOFF, min_age=14, max_age=13)),
        ("pathway_season_span", lambda: _board(season_end=PATH_START - timedelta(1))),
        ("pathway_cutoff_after_season", lambda: _board(
            cutoff_on=END + timedelta(days=1))),
        ("pathway_band_step", lambda: _board(band_step=0)),
        ("pathway_youth_ceiling", lambda: _board(youth_ceiling_age=12)),
        ("pathway_players_empty", lambda: _judge([])),
        ("pathway_player_id", lambda: _judge(
            [PathwayPlayer(0, "Zero", date(2013, 1, 1))])),
        ("pathway_player_name", lambda: _judge(
            [PathwayPlayer(1, " ", date(2013, 1, 1))])),
        ("pathway_born_after_season", lambda: _judge(
            [PathwayPlayer(1, "Future", END + timedelta(days=1))])),
        ("pathway_player_duplicate", lambda: _judge([*_squad(), _squad()[0]])),
    )
    assert_refusals(cases, InputError)


def test_pathway_property_partition_and_spans() -> None:
    rng = random.Random(777001)
    season_days = (END - PATH_START).days + 1
    for trial in range(150):
        players = [PathwayPlayer(
            index + 1, f"P{trial}-{index}",
            date(2010, 1, 1) + timedelta(days=rng.randint(0, 3650)))
            for index in range(rng.randint(1, 25))]
        judged = _judge(players)
        assert (judged.board_in_band + judged.board_ages_out_mid_season
                + judged.board_too_old + judged.board_too_young) == len(players)
        for pathway_line in judged.board_lines:
            assert 0 <= pathway_line.line_days_eligible <= season_days
            if pathway_line.line_category == "in_band":
                assert pathway_line.line_days_eligible == season_days


def test_season_youth_pathway_board_over_registrations(repo, setup) -> None:
    from seasonline.youth_adapters import season_youth_pathway
    from tests.factories import make_player, register_for

    pathway_teams = setup["teams"]
    for index, member in enumerate(_squad()):
        youth_player = make_player(
            repo, member.pathway_name,
            date_of_birth=member.pathway_born.isoformat())
        register_for(repo, youth_player, pathway_teams[index % 2])
    season_board = season_youth_pathway(
        repo, int(setup["season"]["id"]), as_of="2026-09-10",
        cutoff_on=CUTOFF.isoformat())
    assert (season_board["in_band"], season_board["ages_out_mid_season"]) == (2, 1)
    assert (season_board["too_old"], season_board["too_young"]) == (1, 1)
    assert season_board["eligible_basis_points"] == 6000
    assert season_board["earliest_born"] == "2012-09-02"
    ageing = next(season_row for season_row in season_board["players"]
                  if season_row["category"] == "ages_out_mid_season")
    assert ageing["eligible_until"] == "2026-11-19"


def test_season_youth_pathway_refusals(repo, setup) -> None:
    from seasonline.errors import RefusalError
    from seasonline.youth_adapters import season_youth_pathway
    from tests.factories import refused

    pathway_season_id = int(setup["season"]["id"])
    with refused("pathway_no_players", RefusalError):
        season_youth_pathway(repo, pathway_season_id, as_of="2026-09-10")
    with refused("pathway_read_before_cutoff", RefusalError):
        season_youth_pathway(repo, pathway_season_id, as_of="2026-08-01",
                             cutoff_on="2026-09-01")


def test_season_youth_pathway_cli_verb(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    payload = cli_json(capsys, demo_db, "season", "youth-pathway",
                       "--season-id", "1", "--as-of", "2026-10-01",
                       "--min-age", "4", "--max-age", "23")
    assert payload["min_age"] == 4
    assert payload["players"]
    assert payload["eligible_basis_points"] == 3333
