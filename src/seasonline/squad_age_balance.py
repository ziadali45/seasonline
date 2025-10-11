"""Squad age balance against declared band quotas.

A healthy pathway squad mixes ages inside its band instead of
stacking the oldest year.  Quotas are declared per single year
of age; the board counts the squad into those years at an
explicit date and names over-full and empty years exactly.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _balance_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import age_on

__all__ = ("AgeBalanceBoard", "AgeYearLine", "balance_board")


class AgeYearLine(NamedTuple):
    """One single year of age inside the band."""

    balance_line_age: int
    balance_line_players: int
    balance_line_quota: int
    balance_line_share_bp: int
    balance_line_verdict: str


class AgeBalanceBoard(NamedTuple):
    """Whole-squad age shape against the declared quotas."""

    balance_board_lines: tuple[AgeYearLine, ...]
    balance_board_squad: int
    balance_board_outside_band: int
    balance_board_oldest_year_share_bp: int
    balance_board_verdict: str


def balance_board(birth_dates: Sequence[date], *, as_of: date,
                  quotas: dict[int, int],
                  oldest_share_cap_bp: int = 5000) -> AgeBalanceBoard:
    """Count a squad into declared age years at ``as_of``."""
    refuse_empty(birth_dates, "balance_no_players", "no squad birth dates supplied")
    refuse_empty(quotas, "balance_no_quotas", "no age-year quotas declared")
    _balance_bad(any(quota < 0 for quota in quotas.values()),
                 "balance_quota_negative", "an age quota is negative")
    counts: dict[int, int] = {}
    outside = 0
    for born in birth_dates:
        age = age_on(born, as_of)
        if age in quotas:
            counts[age] = counts.get(age, 0) + 1
        else:
            outside += 1
    squad = len(birth_dates)
    lines: list[AgeYearLine] = []
    for age in sorted(quotas):
        players = counts.get(age, 0)
        quota = quotas[age]
        verdict = ("over_quota" if players > quota
                   else "empty" if players == 0 and quota > 0
                   else "within_quota")
        lines.append(AgeYearLine(age, players, quota,
                                 basis_points_of(players, squad), verdict))
    oldest_age = max(quotas)
    oldest_share = basis_points_of(counts.get(oldest_age, 0), squad)
    if outside:
        verdict = "outside_band_present"
    elif oldest_share > oldest_share_cap_bp:
        verdict = "oldest_year_stacked"
    elif any(line.balance_line_verdict == "over_quota" for line in lines):
        verdict = "quota_breach"
    else:
        verdict = "balanced"
    return AgeBalanceBoard(tuple(lines), squad, outside, oldest_share, verdict)
