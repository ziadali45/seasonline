"""Fan membership tiers: members, churn, renewal value.

Membership is judged per tier with declared churn; renewal
value at risk is churned members at tier price, exact cents,
never netted against new joiners.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("MembershipBoard", "MembershipLine", "MembershipTier",
           "membership_board")


class MembershipTier(NamedTuple):
    """Declared members and churn for one tier."""

    member_tier: str
    member_members: int
    member_churned: int
    member_joined: int
    member_price_cents: int


class MembershipLine(NamedTuple):
    """Churn verdict for one membership tier."""

    member_line_tier: str
    member_line_churn_bp: int
    member_line_value_at_risk_cents: int
    member_line_verdict: str


class MembershipBoard(NamedTuple):
    """All tiers with total value at risk."""

    member_lines: tuple[MembershipLine, ...]
    member_value_at_risk_cents: int
    member_net_change: int


def membership_board(tiers: Sequence[MembershipTier], *,
                     max_churn_bp: int = 1500) -> MembershipBoard:
    """Churn and renewal value at risk per tier."""
    refuse_empty(tiers, "membership_no_tiers",
                 "no membership tiers declared")
    lines: list[MembershipLine] = []
    at_risk = net_change = 0
    for tier in tiers:
        refuse_negative("membership_count_negative",
                        f"tier {tier.member_tier!r}",
                        tier.member_members, tier.member_churned,
                        tier.member_joined, tier.member_price_cents)
        churn_bp = basis_points_of(tier.member_churned, tier.member_members)
        risk = tier.member_churned * tier.member_price_cents
        at_risk += risk
        net_change += tier.member_joined - tier.member_churned
        verdict = "high_churn" if churn_bp > max_churn_bp else "stable"
        lines.append(MembershipLine(tier.member_tier, churn_bp, risk,
                                    verdict))
    lines.sort(key=lambda line: -line.member_line_churn_bp)
    return MembershipBoard(tuple(lines), at_risk, net_change)
