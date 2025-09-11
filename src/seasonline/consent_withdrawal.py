"""Consent withdrawal propagation to declared processors.

Withdrawing consent is complete only when every processor
holding the player's data confirms deletion or suppression;
the board names processors still outstanding per withdrawal
with days outstanding, never a single averaged status.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("WithdrawalBoard", "WithdrawalFact", "WithdrawalLine",
           "withdrawal_board")


class WithdrawalFact(NamedTuple):
    """One withdrawal: processors notified and confirmed."""

    withdrawal_reference: str
    withdrawal_requested_on: date
    withdrawal_processors: int
    withdrawal_confirmed: int


class WithdrawalLine(NamedTuple):
    """Propagation verdict for one withdrawal."""

    withdrawal_line_reference: str
    withdrawal_line_outstanding: int
    withdrawal_line_days_open: int
    withdrawal_line_verdict: str


class WithdrawalBoard(NamedTuple):
    """All withdrawals with incomplete count."""

    withdrawal_lines: tuple[WithdrawalLine, ...]
    withdrawal_incomplete: int


def withdrawal_board(withdrawals: Sequence[WithdrawalFact], *,
                     as_of: date,
                     max_days_open: int = 30) -> WithdrawalBoard:
    """Withdrawal propagation judged per request."""
    refuse_empty(withdrawals, "withdrawal_no_requests",
                 "no withdrawals declared")
    refuse_negative("withdrawal_window_negative", "window",
                    max_days_open)
    lines: list[WithdrawalLine] = []
    incomplete = 0
    for withdrawal in withdrawals:
        refuse_negative("withdrawal_count_negative",
                        f"request {withdrawal.withdrawal_reference!r}",
                        withdrawal.withdrawal_processors,
                        withdrawal.withdrawal_confirmed)
        outstanding = (withdrawal.withdrawal_processors
                       - withdrawal.withdrawal_confirmed)
        days_open = (as_of - withdrawal.withdrawal_requested_on).days
        verdict = ("over_confirmed" if outstanding < 0
                   else "complete" if not outstanding
                   else "overdue" if days_open > max_days_open
                   else "propagating")
        incomplete += verdict in ("overdue", "propagating")
        lines.append(WithdrawalLine(withdrawal.withdrawal_reference,
                                    outstanding, days_open, verdict))
    lines.sort(key=lambda line: -line.withdrawal_line_days_open)
    return WithdrawalBoard(tuple(lines), incomplete)
