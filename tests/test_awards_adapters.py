"""Live awards boards over a seeded season."""

from seasonline.awards_adapters import season_award_shortlist, season_award_turnout
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, board_lines, make_player


def test_award_shortlist_and_turnout(repo: Repository, setup: dict) -> None:
    vote_player = make_player(repo, "Alex Star")
    repo.create("award", {"season_id": setup["season"]["id"],
                          "name": "Player of the Season", "category": "player",
                          "player_id": vote_player["id"]},
                actor=ACTOR, at=AT, status="shortlisted")
    vote_board = season_award_shortlist(repo, int(setup["season"]["id"]),
                                        as_of="2026-09-06", min_appearances=0)
    assert vote_board["nominees"] == 1 and vote_board["eligible"] == 1
    assert vote_board["minutes_basis"] == "modelled_from_starts"
    vote_line = board_lines(vote_board)[0]
    assert vote_line["subject"] == "Alex Star" and vote_line["appearances"] == 0
    vote_turnout = season_award_turnout(repo, int(setup["season"]["id"]),
        as_of="2027-05-10", opens_on="2027-05-01", closes_on="2027-05-14",
        eligible_voters=40, ballots_cast=24)
    assert vote_turnout["turnout_basis_points"] == 6000
    assert vote_turnout["verdict"] == "quorum_met"
    assert vote_turnout["ballots_basis"] == "declared_not_stored"
    assert vote_turnout["shortlisted_nominees"] == 1


def test_award_shortlist_empty_season(repo: Repository, setup: dict) -> None:
    vote_board = season_award_shortlist(repo, int(setup["season"]["id"]),
                                        as_of="2026-09-06")
    assert vote_board["nominees"] == 0 and vote_board["lines"] == []
