"""Plan a starting XI and bench that minimise declared player load.

Each player declares a position, minutes in the last 7 and 28 days,
age, days since their last match and availability.  Load is the
acute:chronic workload ratio in basis points -- last week's minutes
against the average week of the last 28 days -- plus a load score
that charges recent minutes and any ratio above the declared sweet
spot.  Selection is per formation position, lowest load first, so a
fresh player beats a tired one in the same position and nobody is
picked out of position to chase a lower score.  Youth players under
the declared rest rules and overloaded seniors are kept out of the
XI by rule, not by ranking luck.  All arithmetic is integer; the
one division (the ratio) rounds half-up and says so.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Player", "PlayerLoad", "acwr_bp", "assess_player", "load_score")

#: Ratio above which extra load score accrues (1.30 in basis points).
SWEET_SPOT_BP = 13_000


class Player(NamedTuple):
    player_id: str
    position: str
    minutes_7d: int
    minutes_28d: int
    age_years: int
    rest_days: int
    available: bool = True


class PlayerLoad(NamedTuple):
    """One player's judged load; status names why they may not start."""

    player_id: str
    position: str
    acwr_bp: int
    load_score: int
    status: str


def _bad(condition: bool, code: str, message: str) -> None:
    if condition:
        raise RefusalError(code, message)


def _validate_player(player: Player) -> None:
    _bad(not player.player_id.strip() or not player.position.strip(),
         "squad_blank_player", "player id and position are required")
    _bad(not 0 <= player.minutes_7d <= 840, "squad_minutes_7d",
         "minutes in 7 days outside 0..840")
    _bad(not 0 <= player.minutes_28d <= 3_360, "squad_minutes_28d",
         "minutes in 28 days outside 0..3360")
    _bad(player.minutes_7d > player.minutes_28d, "squad_minutes_window",
         "7-day minutes cannot exceed 28-day minutes")
    _bad(not 14 <= player.age_years <= 60, "squad_age", "age outside 14..60")
    _bad(player.rest_days < 0, "squad_rest_days", "rest days are negative")


def _validate_players(players: tuple[Player, ...]) -> None:
    _bad(not players, "squad_no_players", "no players declared")
    ids = [player.player_id for player in players]
    _bad(len(set(ids)) != len(ids), "squad_duplicate_player",
         "player ids must be unique")
    for player in players:
        _validate_player(player)


def acwr_bp(player: Player) -> int:
    """Acute:chronic workload ratio in basis points, rounded half-up.

    10_000 means last week exactly matched the average week of the
    last 28 days.  A player with no minutes at all is neutral
    (10_000), not zero: there is no chronic base to spike against.
    """
    _validate_player(player)
    if player.minutes_28d == 0:
        return 10_000
    numerator = 40_000 * player.minutes_7d
    denominator = player.minutes_28d
    return (2 * numerator + denominator) // (2 * denominator)


def load_score(player: Player) -> int:
    """Selection score in minute-equivalents; lower is fresher.

    Recent minutes count double, the chronic base counts at its
    weekly average, and every 25 bp of ratio above the sweet spot
    adds one more minute-equivalent.
    """
    ratio = acwr_bp(player)
    excess = max(0, ratio - SWEET_SPOT_BP) // 25
    return 2 * player.minutes_7d + player.minutes_28d // 4 + excess


def _validate_rules(acwr_cap_bp: int, youth_age: int,
                    youth_max_minutes_7d: int, youth_min_rest_days: int) -> None:
    _bad(not 10_000 <= acwr_cap_bp <= 30_000, "squad_acwr_cap",
         "acwr cap outside 10000..30000 bp")
    _bad(not 15 <= youth_age <= 21, "squad_youth_age", "youth age outside 15..21")
    _bad(not 0 <= youth_max_minutes_7d <= 840, "squad_youth_minutes",
         "youth weekly minute cap outside 0..840")
    _bad(not 0 <= youth_min_rest_days <= 14, "squad_youth_rest",
         "youth minimum rest outside 0..14 days")


def assess_player(player: Player, *, acwr_cap_bp: int = 15_000,
                  youth_age: int = 18, youth_max_minutes_7d: int = 180,
                  youth_min_rest_days: int = 3) -> PlayerLoad:
    """Judge one player: available, overloaded, youth-rested or out.

    Precedence is unavailable, then youth rest, then overload, so
    the named status is the first rule that keeps the player out of
    the XI.  Youth rest triggers below the declared rest days or
    above the declared weekly minutes; overload is a ratio strictly
    above the cap, so a player exactly at the cap may start.
    """
    _validate_rules(acwr_cap_bp, youth_age, youth_max_minutes_7d,
                    youth_min_rest_days)
    ratio = acwr_bp(player)
    if not player.available:
        status = "unavailable"
    elif player.age_years < youth_age and (
            player.rest_days < youth_min_rest_days
            or player.minutes_7d > youth_max_minutes_7d):
        status = "youth_rest"
    elif ratio > acwr_cap_bp:
        status = "overloaded"
    else:
        status = "available"
    return PlayerLoad(player.player_id, player.position, ratio,
                      load_score(player), status)
