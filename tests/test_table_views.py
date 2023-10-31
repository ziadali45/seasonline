"""Computed table views over stored results: tied groups and friends."""

from __future__ import annotations

from seasonline import domain_scheduling, table_views
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, record_result, refused


def _play(repo: Repository, setup: dict, home: int, away: int,
          home_score: int, away_score: int, on: str, round_number: int) -> None:
    fixture = domain_scheduling.schedule_fixture(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(setup["teams"][home]["id"]),
        away_team_id=int(setup["teams"][away]["id"]),
        round_number=round_number, scheduled_on=on, kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]), pitch=1)
    record_result(repo, fixture, home_score, away_score, recorded_on=on)


def test_tied_groups_three_way_mini_table(repo: Repository, setup4: dict) -> None:
    # Alpha/Beta/Gamma each win once in the mini-league and beat Delta, so
    # all sit on 6 points; mini difference orders Alpha (+1), Gamma (0),
    # Beta (-1) even though Beta's 5-0 over Delta gives it the best
    # overall difference by far.
    _play(repo, setup4, 0, 1, 2, 0, "2026-09-05", 1)
    _play(repo, setup4, 1, 2, 1, 0, "2026-09-12", 2)
    _play(repo, setup4, 2, 0, 1, 0, "2026-09-19", 3)
    _play(repo, setup4, 0, 3, 1, 0, "2026-09-26", 4)
    _play(repo, setup4, 1, 3, 5, 0, "2026-10-03", 5)
    _play(repo, setup4, 2, 3, 1, 0, "2026-10-10", 6)
    view = table_views.division_tied_groups(
        repo, int(setup4["division"]["id"]), as_of="2026-10-31")
    assert view["tied_group_count"] == 1
    group = view["groups"][0]
    assert (group["points"], group["teams"], group["positions"],
            group["matches_between"]) == (6, ["Alpha", "Gamma", "Beta"], [1, 2, 3], 3)
    assert [(line["team"], line["mini_played"], line["mini_won"],
             line["mini_lost"], line["mini_scored"], line["mini_conceded"],
             line["mini_difference"], line["mini_points"],
             line["separated_from_next_by"]) for line in group["mini_table"]] == [
        ("Alpha", 2, 1, 1, 2, 1, 1, 3, "head_to_head_difference"),
        ("Gamma", 2, 1, 1, 1, 1, 0, 3, "head_to_head_difference"),
        ("Beta", 2, 1, 1, 1, 2, -1, 3, None),
    ]
    beta = group["mini_table"][2]
    assert beta["overall_difference"] == 4  # best overall, still third


def test_tied_groups_none_when_points_differ(repo: Repository, setup: dict,
                                             fixture: dict) -> None:
    record_result(repo, fixture, 3, 1)
    view = table_views.division_tied_groups(
        repo, int(setup["division"]["id"]), as_of="2026-09-30")
    assert view == {"division_id": int(setup["division"]["id"]),
                    "division": "Premier", "as_of": "2026-09-30",
                    "tied_group_count": 0, "groups": []}
    with refused("not_found", message="division 999"):
        table_views.division_tied_groups(repo, 999, as_of="2026-09-30")


def test_form_splits_home_away_window_and_streaks(repo: Repository,
                                                  setup4: dict) -> None:
    # Alpha: W home, D away, W home, L away, W home, W away.
    _play(repo, setup4, 0, 1, 2, 0, "2026-09-05", 1)
    _play(repo, setup4, 2, 0, 1, 1, "2026-09-12", 2)
    _play(repo, setup4, 0, 3, 3, 1, "2026-09-19", 3)
    _play(repo, setup4, 1, 0, 1, 0, "2026-09-26", 4)
    _play(repo, setup4, 0, 2, 1, 0, "2026-10-03", 5)
    _play(repo, setup4, 3, 0, 0, 2, "2026-10-10", 6)
    view = table_views.team_form_splits(
        repo, int(setup4["teams"][0]["id"]), as_of="2026-10-31", window=4)
    splits = {row["split"]: row for row in view["splits"]}
    assert (splits["all"]["played"], splits["all"]["won"], splits["all"]["drawn"],
            splits["all"]["lost"], splits["all"]["points"],
            splits["all"]["form"]) == (6, 4, 1, 1, 13, "WDWLWW")
    assert (splits["home"]["form"], splits["home"]["points"],
            splits["home"]["clean_sheets"]) == ("WWW", 9, 2)
    assert (splits["away"]["form"], splits["away"]["points"],
            splits["away"]["failed_to_score"]) == ("DLW", 4, 1)
    assert (splits["last_4"]["form"], splits["last_4"]["points"],
            splits["last_4"]["scored"], splits["last_4"]["conceded"]) == (
        "WLWW", 9, 6, 2)
    assert view["streaks"] == {"current_kind": "winning", "current_length": 2,
                               "current_unbeaten": 2, "current_winless": 0,
                               "longest_winning": 2, "longest_unbeaten": 3,
                               "longest_winless": 1}
    from seasonline.errors import InputError

    with refused("form_window_range", InputError, message="between 1 and 60"):
        table_views.team_form_splits(repo, int(setup4["teams"][0]["id"]),
                                     as_of="2026-10-31", window=0)
