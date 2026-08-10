"""Away ticket allocation: loyalty points ballot with fairness caps.

Demand for an away end exceeds supply, so allocation is a declared
ballot: applicants carry loyalty points and a ballot weight grows
with points, but a cap keeps the most loyal applicant from taking
more than the declared multiple of a newcomer's chance.  The draw
is seeded and reproducible; unsuccessful applicants keep a waitlist
order from the same draw, and group applications succeed or fail
together so families are not split by the ballot.
"""

from __future__ import annotations

import random
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Applicant", "BallotOutcome", "ballot_odds_bp",
           "run_ballot", "weights")


class Applicant(NamedTuple):
    """One ballot entry; group entries request seats together."""

    applicant_id: int
    loyalty_points: int
    seats: int = 1


class BallotOutcome(NamedTuple):
    """Winners in draw order, waitlist, seats left unallocated."""

    winners: tuple[int, ...]
    waitlist: tuple[int, ...]
    seats_allocated: int
    seats_remaining: int


def _validate(applicants: tuple[Applicant, ...], capacity: int,
              weight_cap_multiple: int) -> None:
    if capacity <= 0:
        raise RefusalError("ballot_capacity", "capacity must be positive")
    if not applicants:
        raise RefusalError("ballot_no_applicants", "no applicants declared")
    if weight_cap_multiple < 1:
        raise RefusalError("ballot_weight_cap", "weight cap multiple is at least 1")
    if len({a.applicant_id for a in applicants}) != len(applicants):
        raise RefusalError("ballot_duplicate", "applicant ids repeat")
    for applicant in applicants:
        if applicant.loyalty_points < 0:
            raise RefusalError("ballot_points", "loyalty points are non-negative")
        if applicant.seats <= 0:
            raise RefusalError("ballot_seats", "seats requested are positive")
        if applicant.seats > capacity:
            raise RefusalError("ballot_group_too_large",
                               "group exceeds the whole allocation")


def weights(applicants: tuple[Applicant, ...], *,
            points_per_weight: int = 100,
            weight_cap_multiple: int = 10) -> dict[int, int]:
    """Ballot weight per applicant: base 1 plus capped loyalty."""
    if points_per_weight <= 0:
        raise RefusalError("ballot_points_per_weight", "points per weight positive")
    _validate(applicants, max(a.seats for a in applicants), weight_cap_multiple)
    return {a.applicant_id: 1 + min(weight_cap_multiple - 1,
                                     a.loyalty_points // points_per_weight)
            for a in applicants}


def run_ballot(applicants: tuple[Applicant, ...], capacity: int, *,
               seed: int, points_per_weight: int = 100,
               weight_cap_multiple: int = 10) -> BallotOutcome:
    """Seeded weighted draw; groups fit whole or waitlist whole.

    Each applicant draws an exponential race key scaled by weight --
    the standard weighted-without-replacement ordering -- so the
    same seed and inputs always produce the same winners and the
    waitlist is simply the rest of that order.
    """
    _validate(applicants, capacity, weight_cap_multiple)
    weight = weights(applicants, points_per_weight=points_per_weight,
                     weight_cap_multiple=weight_cap_multiple)
    rng = random.Random(seed)
    keyed = sorted(applicants, key=lambda a: (
        rng.random() ** (1.0 / weight[a.applicant_id]), a.applicant_id),
        reverse=True)
    winners: list[int] = []
    waitlist: list[int] = []
    remaining = capacity
    for applicant in keyed:
        if applicant.seats <= remaining:
            winners.append(applicant.applicant_id)
            remaining -= applicant.seats
        else:
            waitlist.append(applicant.applicant_id)
    return BallotOutcome(tuple(winners), tuple(waitlist),
                         capacity - remaining, remaining)


def ballot_odds_bp(applicants: tuple[Applicant, ...], *,
                   points_per_weight: int = 100,
                   weight_cap_multiple: int = 10) -> dict[int, int]:
    """First-draw probability per applicant in basis points."""
    weight = weights(applicants, points_per_weight=points_per_weight,
                     weight_cap_multiple=weight_cap_multiple)
    total = sum(weight.values())
    return {applicant_id: value * 10_000 // total
            for applicant_id, value in sorted(weight.items())}
