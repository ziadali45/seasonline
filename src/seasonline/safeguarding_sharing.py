"""Safeguarding information sharing: declared basis per share.

Safeguarding shares are lawful without consent when a
declared basis exists (risk of harm, statutory duty), but
every share must record its basis and recipient; shares
without either are named, because unrecorded sharing is
where safeguarding and privacy both fail.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _share_bad

__all__ = ("SharingBoard", "SharingFact", "SharingLine", "sharing_board")

SHARING_BASES = ("risk_of_harm", "statutory_duty", "consent",
                 "court_order")


class SharingFact(NamedTuple):
    """One declared safeguarding information share."""

    sharing_reference: str
    sharing_recipient: str
    sharing_basis: str
    sharing_shared_on: date
    sharing_recorded_on: date | None


class SharingLine(NamedTuple):
    """Recording verdict for one share."""

    sharing_line_reference: str
    sharing_line_recipient: str
    sharing_line_verdict: str


class SharingBoard(NamedTuple):
    """All shares with unrecorded count."""

    sharing_lines: tuple[SharingLine, ...]
    sharing_unrecorded: int
    sharing_without_basis: int


def sharing_board(shares: Sequence[SharingFact], *,
                  max_recording_days: int = 2) -> SharingBoard:
    """Safeguarding shares judged on basis and recording."""
    refuse_empty(shares, "sharing_no_shares",
                 "no safeguarding shares declared")
    lines: list[SharingLine] = []
    unrecorded = without_basis = 0
    for share in shares:
        _share_bad(bool(share.sharing_basis)
                   and share.sharing_basis not in SHARING_BASES,
                   "sharing_basis_unknown",
                   f"basis {share.sharing_basis!r} is not declared")
        if not share.sharing_basis or not share.sharing_recipient.strip():
            verdict = "without_basis_or_recipient"
            without_basis += 1
        elif share.sharing_recorded_on is None:
            verdict = "unrecorded"
            unrecorded += 1
        elif (share.sharing_recorded_on
              - share.sharing_shared_on).days > max_recording_days:
            verdict = "recorded_late"
        else:
            verdict = "recorded"
        lines.append(SharingLine(share.sharing_reference,
                                 share.sharing_recipient, verdict))
    lines.sort(key=lambda line: line.sharing_line_reference)
    return SharingBoard(tuple(lines), unrecorded, without_basis)
