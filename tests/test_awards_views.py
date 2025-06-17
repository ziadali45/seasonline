"""Live tally, readiness and honours audit boards."""

import pytest

from seasonline.awards_views import (
    season_award_tally,
    season_awards_readiness,
    season_honours_audit,
)
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import board_lines


def test_award_tally_declared_votes(repo: Repository, setup: dict) -> None:
    tally_board = season_award_tally(
        repo, int(setup["season"]["id"]), as_of="2027-05-15",
        votes="Alex Star:4,2,1;Ben Bench:5,1,2")
    assert tally_board["ballots_basis"] == "declared_not_stored"
    assert tally_board["winners"] == 1
    assert [line["points"] for line in board_lines(tally_board)] == [19, 17]
    with pytest.raises(InputError) as caught:
        season_award_tally(repo, int(setup["season"]["id"]), as_of="2027-05-15",
                           votes="Alex Star:four")
    assert caught.value.code == "vote_tally_format"


def test_awards_readiness_and_honours_empty(repo: Repository, setup: dict) -> None:
    readiness_board = season_awards_readiness(
        repo, int(setup["season"]["id"]), as_of="2027-05-15")
    assert readiness_board["awards"] == 0
    assert readiness_board["verdict"] == "blocked"
    honours_board = season_honours_audit(
        repo, int(setup["season"]["id"]), as_of="2027-05-15")
    assert honours_board["placements"] == 0 and honours_board["lines"] == []
