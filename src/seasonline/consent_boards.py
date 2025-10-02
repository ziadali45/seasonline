"""Consent boards: coverage by purpose and withdrawal propagation.

Coverage is judged per processing purpose and withdrawal is
complete only when every processor confirms; both boards name
gaps in heads per purpose or processor, never averaged.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ConsentBoard", "ConsentLine", "ConsentPurpose",
           "WithdrawalBoard", "WithdrawalFact", "WithdrawalLine",
           "consent_board", "withdrawal_board")




class ConsentPurpose(NamedTuple):
    """Declared consent counts for one processing purpose."""

    consent_purpose: str
    consent_players: int
    consent_recorded: int
    consent_required: bool


class ConsentLine(NamedTuple):
    """Coverage verdict for one processing purpose."""

    consent_line_purpose: str
    consent_line_coverage_bp: int
    consent_line_missing: int
    consent_line_verdict: str


class ConsentBoard(NamedTuple):
    """All purposes with required-purpose gaps counted."""

    consent_lines: tuple[ConsentLine, ...]
    consent_required_gaps: int
    consent_players_missing: int


def consent_board(purposes: Sequence[ConsentPurpose]) -> ConsentBoard:
    """Recorded consent against players, per purpose."""
    refuse_empty(purposes, "consent_no_purposes",
                 "no processing purposes declared")
    lines: list[ConsentLine] = []
    gaps = missing_total = 0
    for purpose in purposes:
        refuse_negative("consent_count_negative",
                        f"purpose {purpose.consent_purpose!r}",
                        purpose.consent_players,
                        purpose.consent_recorded)
        missing = purpose.consent_players - purpose.consent_recorded
        verdict = ("over_recorded" if missing < 0
                   else "complete" if not missing
                   else "required_gap" if purpose.consent_required
                   else "optional_gap")
        gaps += verdict == "required_gap"
        missing_total += max(0, missing)
        lines.append(ConsentLine(
            purpose.consent_purpose,
            basis_points_of(purpose.consent_recorded,
                            purpose.consent_players),
            missing, verdict))
    lines.sort(key=lambda line: line.consent_line_coverage_bp)
    return ConsentBoard(tuple(lines), gaps, missing_total)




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
