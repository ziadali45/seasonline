"""Media rights distribution: equal share, merit, facility fees.

A rights pool in cents splits three ways by declared basis points:
an equal share per club, a merit share by final league position
(linear ladder from first to last), and facility fees per televised
appearance.  Every cent is accounted: largest-remainder rounding
keeps the distribution summing exactly to the pool, and the
remainder order is declared (largest fractional part, then club id)
so two runs of the same inputs pay identically.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("ClubRights", "RightsSplit", "distribute_rights",
           "rights_ratio", "solidarity_payment")


class ClubRights(NamedTuple):
    """One club's inputs: final position and TV appearances."""

    club_id: int
    position: int
    tv_appearances: int


class RightsSplit(NamedTuple):
    """Per-club cents with the three legs itemised."""

    club_id: int
    equal_cents: int
    merit_cents: int
    facility_cents: int
    total_cents: int


def _validate(pool_cents: int, clubs: tuple[ClubRights, ...],
              equal_bp: int, merit_bp: int, facility_bp: int) -> None:
    if pool_cents <= 0:
        raise RefusalError("rights_pool", "pool must be positive")
    if not clubs:
        raise RefusalError("rights_no_clubs", "no clubs declared")
    if equal_bp + merit_bp + facility_bp != 10_000:
        raise RefusalError("rights_split_sum", "split legs must sum to 10000 bp")
    if min(equal_bp, merit_bp, facility_bp) < 0:
        raise RefusalError("rights_split_negative", "split legs are non-negative")
    if len({club.club_id for club in clubs}) != len(clubs):
        raise RefusalError("rights_duplicate_club", "club ids repeat")
    positions = sorted(club.position for club in clubs)
    if positions != list(range(1, len(clubs) + 1)):
        raise RefusalError("rights_positions", "positions must be 1..n exactly")
    if any(club.tv_appearances < 0 for club in clubs):
        raise RefusalError("rights_appearances", "appearances are non-negative")
    if facility_bp and not any(club.tv_appearances for club in clubs):
        raise RefusalError("rights_no_appearances",
                           "facility leg needs appearances")


def _largest_remainder(pool: int, weights: dict[int, int]) -> dict[int, int]:
    total_weight = sum(weights.values())
    shares = {club: pool * weight // total_weight
              for club, weight in weights.items()}
    remainder = pool - sum(shares.values())
    order = sorted(weights, key=lambda club: (
        -(pool * weights[club] % total_weight), club))
    for club in order[:remainder]:
        shares[club] += 1
    return shares


def distribute_rights(pool_cents: int, clubs: tuple[ClubRights, ...], *,
                      equal_bp: int = 5_000, merit_bp: int = 2_500,
                      facility_bp: int = 2_500) -> tuple[RightsSplit, ...]:
    """Split the pool; rows ordered by club id, summing to the pool."""
    _validate(pool_cents, clubs, equal_bp, merit_bp, facility_bp)
    legs = {"equal": pool_cents * equal_bp // 10_000,
            "merit": pool_cents * merit_bp // 10_000}
    legs["facility"] = pool_cents - legs["equal"] - legs["merit"]
    count = len(clubs)
    equal = _largest_remainder(legs["equal"],
                               {club.club_id: 1 for club in clubs})
    merit = _largest_remainder(
        legs["merit"],
        {club.club_id: count + 1 - club.position for club in clubs})
    facility = (_largest_remainder(
        legs["facility"],
        {club.club_id: club.tv_appearances for club in clubs})
        if legs["facility"] else {club.club_id: 0 for club in clubs})
    return tuple(
        RightsSplit(club.club_id, equal[club.club_id], merit[club.club_id],
                    facility[club.club_id],
                    equal[club.club_id] + merit[club.club_id]
                    + facility[club.club_id])
        for club in sorted(clubs, key=lambda c: c.club_id))


def solidarity_payment(pool_cents: int, *, relegated: int,
                       seasons_since: int, parachute_bp: tuple[int, ...],
                       ) -> tuple[int, ...]:
    """Parachute payments per relegated club by seasons since drop.

    The declared ladder gives basis points of an equal share for
    the first, second, ... season after relegation; a club past
    the ladder receives zero, named by position in the tuple.
    """
    if pool_cents <= 0 or relegated <= 0:
        raise RefusalError("rights_solidarity_inputs",
                           "pool and relegated count are positive")
    if seasons_since < 1:
        raise RefusalError("rights_solidarity_seasons", "seasons since is positive")
    if not parachute_bp or any(not 0 <= bp <= 10_000 for bp in parachute_bp):
        raise RefusalError("rights_parachute_ladder", "ladder legs are 0..10000 bp")
    if list(parachute_bp) != sorted(parachute_bp, reverse=True):
        raise RefusalError("rights_parachute_order", "ladder must not increase")
    if seasons_since > len(parachute_bp):
        return tuple(0 for _ in range(relegated))
    each = pool_cents * parachute_bp[seasons_since - 1] // 10_000 // relegated
    return tuple(each for _ in range(relegated))


def rights_ratio(splits: tuple[RightsSplit, ...]) -> int:
    """Top-to-bottom total ratio in basis points (10000 = equal)."""
    if not splits:
        raise RefusalError("rights_no_splits", "no splits declared")
    totals = [split.total_cents for split in splits]
    if min(totals) <= 0:
        raise RefusalError("rights_zero_total", "a club received nothing")
    return max(totals) * 10_000 // min(totals)
