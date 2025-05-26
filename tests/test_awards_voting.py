"""Awards voting: shortlist eligibility gates."""

from seasonline.awards_voting import NomineeFact, shortlist_lines
from seasonline.errors import InputError
from tests.factories import assert_refusals


def nominee_row(award_id: int = 1, **overrides: object) -> NomineeFact:
    """One shortlisted player nominee with a full season."""
    nominee_base = NomineeFact(nom_award_id=award_id, nom_award="Player of the Season",
        nom_category="player", nom_subject="Alex Star", nom_status="shortlisted",
        nom_appearances=12, nom_starts=10, nom_goals=7, nom_cards=2)
    return nominee_base._replace(**overrides)


def test_shortlist_lines_gate_appearances_minutes_and_discipline() -> None:
    vote_board = shortlist_lines((
        nominee_row(1),
        nominee_row(2, nom_subject="Ben Bench", nom_appearances=3, nom_starts=1),
        nominee_row(3, nom_subject="Cal Carded", nom_cases=1),
        nominee_row(4, nom_subject="Dee Done", nom_status="awarded"),
    ), min_appearances=5, min_minutes=450)
    assert [row.nom_award_id for row in vote_board] == [1, 3, 4, 2]
    assert vote_board[0].nom_verdict == "eligible"
    assert vote_board[0].nom_modelled_minutes == 900
    assert vote_board[1].nom_blockers == ("discipline_cases:1>0",)
    assert vote_board[2].nom_blockers == ("status_not_open:awarded",)
    assert vote_board[3].nom_blockers == (
        "appearances:3<5", "modelled_minutes:90<450")


def test_shortlist_lines_refuse_malformed_facts() -> None:
    assert_refusals((
        ("vote_nominees_empty", lambda: shortlist_lines(())),
        ("vote_min_appearances",
         lambda: shortlist_lines((nominee_row(),), min_appearances=-1)),
        ("vote_minutes_per_start",
         lambda: shortlist_lines((nominee_row(),), minutes_per_start=0)),
        ("vote_min_minutes", lambda: shortlist_lines((nominee_row(),), min_minutes=-1)),
        ("vote_max_cases", lambda: shortlist_lines((nominee_row(),), max_cases=-1)),
        ("vote_nominee_names",
         lambda: shortlist_lines((nominee_row(nom_subject=" "),))),
        ("vote_nominee_duplicate",
         lambda: shortlist_lines((nominee_row(1), nominee_row(1)))),
        ("vote_nominee_counts",
         lambda: shortlist_lines((nominee_row(nom_starts=99),))),
    ), InputError)
