"""Two-legged tie recording: aggregate, away goals, extra time, penalties."""

from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    bracket_rows,
    make_bracket,
    record_tie,
    refused,
    seed_bracket,
    seeded_playoff,
)


def test_away_goals_decide_two_legged_tie(repo: Repository) -> None:
    setup, _bracket, semis = seeded_playoff(
        repo, name="Away Cup", legs=2, away_goals=True)
    # Alpha v Delta: 1-1 then 2-2 at Delta, Alpha's two away goals win it.
    outcome = record_tie(repo, semis[0], first_home_goals=1,
                         first_away_goals=1, second_home_goals=2,
                         second_away_goals=2)
    assert outcome["decided_by"] == "away_goals"
    assert outcome["winner_team_id"] == setup["teams"][0]["id"]
    assert (outcome["aggregate_home_goals"],
            outcome["aggregate_away_goals"]) == (3, 3)
    assert outcome["advanced_to"]["home_team_id"] == setup["teams"][0]["id"]


def test_away_goals_off_level_tie_refuses_undecided(repo: Repository) -> None:
    _setup, bracket, semis = seeded_playoff(repo, name="Level Cup", legs=2)
    with refused("tie_undecided", message="extra_time"):
        record_tie(repo, semis[0], first_home_goals=1, first_away_goals=1,
                   second_home_goals=2, second_away_goals=2)
    slot_after = bracket_rows(repo, bracket, round_name="semi-final")[0]
    assert slot_after["status"] == "seeded" and slot_after["winner"] is None


def test_extra_time_then_penalties_recorded(repo: Repository) -> None:
    setup, _cup, semis = seeded_playoff(repo, name="Shootout Cup", legs=2)
    outcome = record_tie(repo, semis[1], first_home_goals=0,
                         first_away_goals=0, second_home_goals=1,
                         second_away_goals=1, extra_time_home_goals=1,
                         extra_time_away_goals=1, penalties_home_goals=4,
                         penalties_away_goals=2)
    assert outcome["decided_by"] == "penalties"
    assert outcome["winner_team_id"] == setup["teams"][1]["id"]


def test_leg_count_mismatch_refuses(repo: Repository) -> None:
    setup, _two, semis = seeded_playoff(repo, name="Two Leg", legs=2)
    with refused("tie_second_leg_required"):
        record_tie(repo, semis[0], first_home_goals=2, first_away_goals=0)
    one_leg = make_bracket(repo, setup, name="One Leg")
    one_semi = seed_bracket(repo, one_leg)[0]
    with refused("tie_single_leg"):
        record_tie(repo, one_semi, first_home_goals=2, first_away_goals=0,
                   second_home_goals=1, second_away_goals=1)
    with refused("second_leg_pair", InputError):
        record_tie(repo, one_semi, first_home_goals=3, first_away_goals=0,
                   second_home_goals=1)
