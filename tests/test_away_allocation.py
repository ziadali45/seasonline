"""Away ballot: capped loyalty weights, seeded draw, group integrity."""

import pytest

from seasonline.away_allocation import (
    Applicant,
    ballot_odds_bp,
    run_ballot,
    weights,
)
from seasonline.errors import RefusalError

APPLICANTS = tuple(Applicant(i, i * 50) for i in range(1, 21))


def test_weights_cap_loyalty_advantage() -> None:
    outcome = weights((Applicant(1, 0), Applicant(2, 500),
                       Applicant(3, 100_000)))
    assert outcome == {1: 1, 2: 6, 3: 10}
    odds = ballot_odds_bp((Applicant(1, 0), Applicant(2, 0)))
    assert odds == {1: 5000, 2: 5000}


def test_ballot_reproducible_and_capacity_exact() -> None:
    first = run_ballot(APPLICANTS, 5, seed=42)
    second = run_ballot(APPLICANTS, 5, seed=42)
    assert first == second
    assert len(first.winners) == 5
    assert len(first.waitlist) == 15
    assert first.seats_allocated == 5
    assert first.seats_remaining == 0
    assert set(first.winners).isdisjoint(first.waitlist)


def test_groups_fit_whole_or_waitlist() -> None:
    applicants = (Applicant(1, 0, seats=4), Applicant(2, 0, seats=4),
                  Applicant(3, 0, seats=2))
    outcome = run_ballot(applicants, 6, seed=7)
    assert outcome.seats_allocated <= 6
    assert 1 in outcome.winners or 1 in outcome.waitlist
    assert outcome.seats_remaining == 6 - outcome.seats_allocated


def test_ballot_refusals() -> None:
    with pytest.raises(RefusalError) as caught:
        run_ballot(APPLICANTS, 0, seed=1)
    assert caught.value.code == "ballot_capacity"
    with pytest.raises(RefusalError) as caught:
        run_ballot((Applicant(1, 0, seats=10),), 5, seed=1)
    assert caught.value.code == "ballot_group_too_large"
    with pytest.raises(RefusalError):
        run_ballot((Applicant(1, -1),), 5, seed=1)
