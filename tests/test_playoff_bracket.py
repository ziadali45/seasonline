"""Field plan and bye seeding: non-power-of-two playoff fields."""

from seasonline import playoff_bracket
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    assert_refusals,
    bracket_rows,
    league_setup,
    make_bracket,
    played_division,
    seed_bracket,
)


def test_field_plan_sizes_and_byes() -> None:
    six = playoff_bracket.field_plan(6)
    assert (six.bracket_size, six.byes, six.first_round_matches) == (8, 2, 2)
    assert six.total_slots == 7
    assert six.rounds == ("quarter-final", "semi-final", "final")
    assert playoff_bracket.bye_seeds(6) == (1, 2)
    assert playoff_bracket.bye_seeds(5) == (1, 2, 3)
    assert playoff_bracket.bye_seeds(8) == ()
    assert playoff_bracket.bye_seeds(9) == (1, 4, 5, 2, 7, 3, 6)
    assert playoff_bracket.field_plan(2).rounds == ("final",)
    assert_refusals(
        [("bracket_entrants", lambda: playoff_bracket.field_plan(1)),
         ("bracket_entrants", lambda: playoff_bracket.field_plan(65)),
         ("bracket_size", lambda: playoff_bracket.seed_order(6)),
         ("bracket_round", lambda: playoff_bracket.size_for_round("play-in")),
         ("bracket_seed", lambda: playoff_bracket.chalk_path(7, 6))],
        InputError)


def test_first_round_pairings_fold_with_byes() -> None:
    pairings = playoff_bracket.first_round_pairings(6)
    assert [(p.slot_number, p.home_seed, p.away_seed) for p in pairings] == [
        (1, 1, None), (2, 4, 5), (3, 2, None), (4, 3, 6)]
    assert playoff_bracket.chalk_path(6, 8) == (
        ("quarter-final", 3), ("semi-final", 2), ("final", 1))
    assert playoff_bracket.chalk_path(1, 6) == (
        ("quarter-final", None), ("semi-final", 4), ("final", 2))
    assert playoff_bracket.round_name_for_size(16) == "round-of-16"


def test_three_team_bracket_bye_advances_top_seed(repo: Repository) -> None:
    setup = played_division(repo)
    trio = make_bracket(repo, setup, name="Trio Cup", seeds=3, legs=2,
                        away_goals=True)
    assert trio["slots_total"] == 3 and trio["away_goals_rule"] == 1
    assert [row["status"] for row in seed_bracket(repo, trio)] == [
        "bye", "seeded"]
    final = bracket_rows(repo, trio, round_name="final")[0]
    assert (final["home_team"], final["home_seed"]) == ("Alpha", 1)
    assert final["away_team"] is None and final["status"] == "empty"
    semi = bracket_rows(repo, trio, round_name="semi-final",
                        status="seeded")[0]
    assert (semi["home_team"], semi["away_team"]) == ("Beta", "Gamma")


def test_six_team_bracket_two_byes_wait_in_semis(repo: Repository) -> None:
    names = ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta")
    setup = league_setup(repo, names)
    six_cup = make_bracket(repo, setup, name="Six Cup", seeds=6)
    assert [row["status"] for row in seed_bracket(repo, six_cup)] == [
        "bye", "seeded", "bye", "seeded"]
    semis = bracket_rows(repo, six_cup, round_name="semi-final")
    # No results played: alphabetical table order gives Alpha/Beta the byes.
    assert [(row["home_team"], row["away_team"]) for row in semis] == [
        ("Alpha", None), ("Beta", None)]
    quarters = bracket_rows(repo, six_cup, round_name="quarter-final",
                            status="seeded")
    assert [(row["home_team"], row["away_team"]) for row in quarters] == [
        ("Epsilon", "Gamma"), ("Delta", "Zeta")]
