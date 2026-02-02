"""Awards voting: shortlist eligibility gates."""

from dataclasses import replace

from seasonline.awards_voting import NomineeFact, shortlist_lines
from tests.factories import refusal_batch


def nominee_row(award_id: int = 1, **overrides: object) -> NomineeFact:
    """One shortlisted player nominee with a full season."""
    nominee_base = NomineeFact(nom_award_id=award_id, nom_award="Player of the Season",
        nom_category="player", nom_subject="Alex Star", nom_status="shortlisted",
        nom_appearances=12, nom_starts=10, nom_goals=7, nom_cards=2)
    return replace(nominee_base, **overrides)


def test_shortlist_lines_gate_appearances_minutes_and_discipline() -> None:
    vote_board = shortlist_lines((nominee_row(1),
        nominee_row(2, nom_subject="Ben Bench", nom_appearances=3, nom_starts=1),
        nominee_row(3, nom_subject="Cal Carded", nom_cases=1),
        nominee_row(4, nom_subject="Dee Done", nom_status="awarded"),
    ), min_appearances=5, min_minutes=450)
    assert [row.nom_award_id for row in vote_board] == [1, 3, 4, 2]
    assert vote_board[0].nom_verdict == "eligible"
    assert vote_board[0].nom_modelled_minutes == 900
    assert vote_board[1].nom_blockers == ("discipline_cases:1>0",)
    assert vote_board[2].nom_blockers == ("status_not_open:awarded",)
    assert vote_board[3].nom_blockers == ("appearances:3<5", "modelled_minutes:90<450")


def test_shortlist_lines_refuse_malformed_facts() -> None:
    with refusal_batch("shortlist_lines_refuse_malformed_facts") as case:
        case('vote_nominees_empty', lambda: shortlist_lines(()))
        case('vote_min_appearances', lambda: shortlist_lines((nominee_row(),), min_appearances=-1))
        case('vote_minutes_per_start',
             lambda: shortlist_lines((nominee_row(),), minutes_per_start=0))
        case("vote_min_minutes", lambda: shortlist_lines((nominee_row(),), min_minutes=-1))
        case("vote_max_cases", lambda: shortlist_lines((nominee_row(),), max_cases=-1))
        case("vote_nominee_names", lambda: shortlist_lines((nominee_row(nom_subject=" "),)))
        case("vote_nominee_duplicate", lambda: shortlist_lines((nominee_row(1), nominee_row(1))))
        case('vote_nominee_counts', lambda: shortlist_lines((nominee_row(nom_starts=99),)))


def test_turnout_verdict_window_and_quorum() -> None:
    from seasonline.awards_voting import turnout_verdict

    vote_open = turnout_verdict(opens_on="2027-05-01", closes_on="2027-05-14",
                                as_of="2027-05-10", eligible_voters=40, ballots_cast=10)
    assert vote_open.vote_window_days == 14 and vote_open.vote_days_remaining == 4
    assert vote_open.vote_turnout_basis_points == 2500
    assert vote_open.vote_state == "open" and vote_open.vote_verdict == "quorum_at_risk"
    vote_closed = turnout_verdict(opens_on="2027-05-01", closes_on="2027-05-14",
                                  as_of="2027-05-20", eligible_voters=40, ballots_cast=24)
    assert vote_closed.vote_state == "closed"
    assert vote_closed.vote_verdict == "quorum_met"
    assert vote_closed.vote_turnout_basis_points == 6000
    with refusal_batch("turnout_verdict_window_and_quorum") as case:
        case('vote_window_order',
             lambda: turnout_verdict(
                 opens_on='2027-05-14',
                 closes_on='2027-05-01',
                 as_of='2027-05-10',
                 eligible_voters=40,
                 ballots_cast=0,
             ))
        case('vote_ballots_cast',
             lambda: turnout_verdict(
                 opens_on='2027-05-01',
                 closes_on='2027-05-14',
                 as_of='2027-05-10',
                 eligible_voters=40,
                 ballots_cast=41,
             ))
        case('vote_quorum',
             lambda: turnout_verdict(
                 opens_on='2027-05-01',
                 closes_on='2027-05-14',
                 as_of='2027-05-10',
                 eligible_voters=40,
                 ballots_cast=0,
                 quorum_bp=0,
             ))


def test_tally_lines_weighted_points_and_exact_ties() -> None:
    from seasonline.awards_voting import TallyFact, tally_lines

    vote_board = tally_lines((TallyFact("Alex Star", 4, 2, 1), TallyFact("Ben Bench", 5, 1, 2),
        TallyFact("Cal Carded", 1, 0, 0),))
    assert [row.tally_subject for row in vote_board] == ["Ben Bench", "Alex Star", "Cal Carded"]
    assert [row.tally_weighted_points for row in vote_board] == [19, 17, 3]
    assert [row.tally_rank for row in vote_board] == [1, 2, 3]
    assert vote_board[0].tally_verdict == "winner"
    assert vote_board[0].tally_share_basis_points == 4871
    vote_tied = tally_lines((TallyFact("Alex Star", 2, 0, 0),
                             TallyFact("Ben Bench", 0, 3, 0),
                             TallyFact("Cal Carded", 0, 0, 1)))
    assert [row.tally_rank for row in vote_tied] == [1, 1, 3]
    assert [row.tally_verdict for row in vote_tied] == [
        "tied_winner", "tied_winner", "placed"]
    assert all(row.tally_tied for row in vote_tied[:2])
    with refusal_batch("tally_lines_weighted_points_and_exact_ties") as case:
        case('vote_tally_empty', lambda: tally_lines(()))
        case("vote_weights", lambda: tally_lines(
            (TallyFact("Alex Star", 1),), player_weight=0, coach_weight=0,
            media_weight=0))
        case("vote_tally_duplicate", lambda: tally_lines(
            (TallyFact("Alex Star", 1), TallyFact("Alex Star", 2))))
        case('vote_tally_votes', lambda: tally_lines((TallyFact('Alex Star', -1),)))


def test_tally_ranks_are_dense_over_distinct_points() -> None:
    from seasonline.awards_voting import TallyFact, tally_lines

    for vote_scale in (1, 2, 5):
        scaled_board = tally_lines((TallyFact("Alex", 3 * vote_scale, 0, 0),
            TallyFact("Ben", 3 * vote_scale, 0, 0),
            TallyFact("Cid", 1 * vote_scale, 0, 0),
            TallyFact("Dee", 0, 0, 0)))
        assert [row.tally_rank for row in scaled_board] == [1, 1, 3, 4]
        assert sum(row.tally_share_basis_points for row in scaled_board) <= 10000


def test_shortlist_card_cap_leg_and_exact_rates() -> None:
    vote_board = shortlist_lines((nominee_row(1), nominee_row(2, nom_subject="Ben Bench",
        nom_appearances=0, nom_starts=0, nom_goals=0, nom_cards=0)), max_cards=1)
    vote_star = next(row for row in vote_board if row.nom_award_id == 1)
    assert vote_star.nom_blockers == ("cards:2>1",)
    assert vote_star.nom_start_share_bp == 8333
    assert vote_star.nom_goals_per_appearance_bp == 5833
    assert vote_star.nom_cards_per_appearance_bp == 1666
    vote_bench = next(row for row in vote_board if row.nom_award_id == 2)
    assert vote_bench.nom_start_share_bp == 0
    assert vote_bench.nom_goals_per_appearance_bp == 0
    with refusal_batch("shortlist_card_cap_leg_and_exact_rates") as case:
        case('vote_max_cards', lambda: shortlist_lines((nominee_row(),), max_cards=-1))


def test_turnout_shortfall_and_elapsed_exact() -> None:
    from seasonline.awards_voting import turnout_verdict

    vote_shortfall_open = turnout_verdict(opens_on="2027-05-01", closes_on="2027-05-14",
        as_of="2027-05-10", eligible_voters=40, ballots_cast=10)
    assert vote_shortfall_open.vote_days_elapsed == 9
    assert vote_shortfall_open.vote_ballots_remaining == 30
    assert vote_shortfall_open.vote_quorum_shortfall == 10
    vote_shortfall_closed = turnout_verdict(opens_on="2027-05-01", closes_on="2027-05-14",
        as_of="2027-05-20", eligible_voters=40, ballots_cast=24)
    assert vote_shortfall_closed.vote_days_elapsed == 13
    assert vote_shortfall_closed.vote_ballots_remaining == 16
    assert vote_shortfall_closed.vote_quorum_shortfall == 0
    vote_early = turnout_verdict(opens_on="2027-05-01", closes_on="2027-05-14",
        as_of="2027-04-25", eligible_voters=41, ballots_cast=0, quorum_bp=3333)
    assert vote_early.vote_days_elapsed == 0
    assert vote_early.vote_quorum_shortfall == 14


def test_tally_margin_and_bloc_shares_exact() -> None:
    from seasonline.awards_voting import TallyFact, tally_lines

    vote_board = tally_lines((TallyFact("Alex Star", 4, 2, 1),
        TallyFact("Ben Bench", 5, 1, 2), TallyFact("Cal Carded", 1, 0, 0)))
    vote_by_subject = {row.tally_subject: row for row in vote_board}
    assert vote_by_subject["Ben Bench"].tally_margin_to_leader == 0
    assert vote_by_subject["Alex Star"].tally_margin_to_leader == 2
    assert vote_by_subject["Cal Carded"].tally_margin_to_leader == 16
    assert vote_by_subject["Alex Star"].tally_player_share_bp == 4000
    assert vote_by_subject["Alex Star"].tally_coach_share_bp == 6666
    assert vote_by_subject["Alex Star"].tally_media_share_bp == 3333
    assert vote_by_subject["Ben Bench"].tally_player_share_bp == 5000
    assert sum(row.tally_player_share_bp for row in vote_board) <= 10000
    assert sum(row.tally_coach_share_bp for row in vote_board) <= 10000
    assert sum(row.tally_media_share_bp for row in vote_board) <= 10000


def test_declared_votes_refuse_duplicate_and_huge_counts() -> None:
    from seasonline.awards_views import parse_declared_votes

    assert [fact.tally_subject for fact in parse_declared_votes(
        "Alex Star:4,2,1;Ben Bench:5,1,2")] == ["Alex Star", "Ben Bench"]
    with refusal_batch("declared_votes_refuse_duplicate_and_huge_counts") as case:
        case('vote_tally_format', lambda: parse_declared_votes('Alex Star:1,0,0;Alex Star:2,0,0'))
        case('vote_tally_format', lambda: parse_declared_votes('Alex Star:1000001,0,0'))
