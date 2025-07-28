"""Stewarding ratios by stand risk category.

Higher-risk stands declare tighter steward ratios and a
minimum qualified (SIA-style) share.  The board counts
stewards needed per stand exactly and names shortfalls in
heads, never percentages alone.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _steward_bad
from seasonline.money import basis_points_of

__all__ = ("StewardBoard", "StewardLine", "StewardStand", "steward_board")


class StewardStand(NamedTuple):
    """One stand's crowd, stewards and declared ratio."""

    steward_stand: str
    steward_crowd: int
    steward_stewards: int
    steward_qualified: int
    steward_max_crowd_per_steward: int
    steward_min_qualified_bp: int


class StewardLine(NamedTuple):
    """Stewarding verdict for one stand."""

    steward_line_stand: str
    steward_line_needed: int
    steward_line_short: int
    steward_line_qualified_bp: int
    steward_line_verdict: str


class StewardBoard(NamedTuple):
    """All stands with total steward shortfall."""

    steward_lines: tuple[StewardLine, ...]
    steward_total_short: int
    steward_action_needed: int


def steward_board(stands: Sequence[StewardStand]) -> StewardBoard:
    """Ratio and qualified-share verdict per stand."""
    refuse_empty(stands, "steward_no_stands", "no stands declared")
    lines: list[StewardLine] = []
    total_short = action = 0
    for stand in stands:
        refuse_negative("steward_count_negative",
                        f"stand {stand.steward_stand!r}",
                        stand.steward_crowd, stand.steward_stewards,
                        stand.steward_qualified)
        _steward_bad(stand.steward_max_crowd_per_steward <= 0,
                     "steward_ratio_not_positive",
                     f"stand {stand.steward_stand!r} ratio must be positive")
        needed = (-(-stand.steward_crowd // stand.steward_max_crowd_per_steward)
                  if stand.steward_crowd else 0)
        short = max(0, needed - stand.steward_stewards)
        qualified_bp = basis_points_of(stand.steward_qualified,
                                       stand.steward_stewards)
        verdict = ("unstewarded" if stand.steward_crowd
                   and not stand.steward_stewards
                   else "short_stewards" if short
                   else "qualified_share_low"
                   if qualified_bp < stand.steward_min_qualified_bp
                   else "staffed")
        total_short += short
        action += verdict != "staffed"
        lines.append(StewardLine(stand.steward_stand, needed, short,
                                 qualified_bp, verdict))
    lines.sort(key=lambda line: -line.steward_line_short)
    return StewardBoard(tuple(lines), total_short, action)
