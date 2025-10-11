"""Commercial rights inventory: sold, available, expiring.

Rights are declared assets (naming, shirt, boards, media)
with status and expiry; the board values sold versus
available inventory in cents and names rights expiring
inside a declared window so renewal starts in time.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _rights_bad
from seasonline.money import basis_points_of

__all__ = ("RightFact", "RightsBoard", "RightsLine", "rights_board")

RIGHT_STATUSES = ("available", "sold", "reserved", "withdrawn")


class RightFact(NamedTuple):
    """One declared commercial right and its asking value."""

    right_name: str
    right_category: str
    right_status: str
    right_value_cents: int
    right_expires_on: date | None


class RightsLine(NamedTuple):
    """One right judged for expiry pressure."""

    rights_line_name: str
    rights_line_status: str
    rights_line_value_cents: int
    rights_line_verdict: str


class RightsBoard(NamedTuple):
    """Inventory value split and expiring count."""

    rights_lines: tuple[RightsLine, ...]
    rights_sold_cents: int
    rights_available_cents: int
    rights_sold_share_bp: int
    rights_expiring_soon: int


def rights_board(rights: Sequence[RightFact], *, as_of: date,
                 warning_days: int = 90) -> RightsBoard:
    """Sold/available value and expiry pressure per right."""
    refuse_empty(rights, "rights_no_inventory",
                 "no commercial rights declared")
    lines: list[RightsLine] = []
    sold = available = expiring = 0
    for right in rights:
        _rights_bad(right.right_status not in RIGHT_STATUSES,
                    "rights_status_unknown",
                    f"right {right.right_name!r} status "
                    f"{right.right_status!r} unknown")
        refuse_negative("rights_value_negative",
                        f"right {right.right_name!r}",
                        right.right_value_cents)
        days_left = ((right.right_expires_on - as_of).days
                     if right.right_expires_on is not None else None)
        verdict = ("expired" if days_left is not None and days_left < 0
                   else "expiring_soon"
                   if days_left is not None and days_left <= warning_days
                   else right.right_status)
        expiring += verdict in ("expired", "expiring_soon")
        sold += right.right_value_cents if right.right_status == "sold" else 0
        available += (right.right_value_cents
                      if right.right_status == "available" else 0)
        lines.append(RightsLine(right.right_name, right.right_status,
                                right.right_value_cents, verdict))
    lines.sort(key=lambda line: -line.rights_line_value_cents)
    return RightsBoard(tuple(lines), sold, available,
                       basis_points_of(sold, sold + available), expiring)
