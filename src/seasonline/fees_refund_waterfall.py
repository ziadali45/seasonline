"""Pure refund waterfall: which held money a refund unwinds first.

A party refund returns cash the club still holds for them.  Unallocated
money goes first (it was never applied to an invoice), oldest payment
first; then allocated money unwinds newest allocation first, so the
oldest settled invoices stay settled longest.  A refund above the
total held is a blocker naming both figures, never a silent clamp to
whatever happens to be available.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import collect_blockers, require_input, require_positive
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

REFUND_KINDS = ("unallocated", "allocated")


class RefundSource(NamedTuple):
    source_id: str
    payment_id: int
    invoice_id: int | None
    kind: str  # refund source kind
    available_cents: int
    received_on: str


class RefundSlice(NamedTuple):
    source_id: str
    payment_id: int
    invoice_id: int | None
    kind: str  # refund slice kind
    amount_cents: int  # refund slice amount cents
    remaining_cents: int


@dataclass(slots=True, frozen=True, eq=True)  # refund judgement
class RefundVerdict(BlockerVerdict):
    amount_cents: int  # refund verdict amount cents
    available_cents: int
    slices: tuple[RefundSlice, ...]


def _order(source: RefundSource) -> tuple[int, str, str]:
    # Unallocated oldest-first; allocated newest-first via negated date
    # is not possible on text, so allocated sorts by reversed ordinal.
    received = parse_date(source.received_on, field="received_on")
    if source.kind == "unallocated":
        return (0, received.isoformat(), source.source_id)
    return (1, f"{999999 - received.toordinal():06d}", source.source_id)


def refund_waterfall(amount_cents: int,
                     sources: Sequence[RefundSource]) -> RefundVerdict:
    """Judge and slice one refund across held-money sources."""
    require_positive(amount_cents, "refund_amount",
                     "refund amount must be positive cents")
    ids = [source.source_id for source in sources]
    require_input(len(set(ids)) == len(ids), "refund_source",
                  "refund source ids must be unique")
    for source in sources:
        require_input(source.kind in REFUND_KINDS, "refund_kind",
                      f"unknown refund source kind {source.kind!r}")
        require_input(source.available_cents >= 0, "refund_available",
                      f"source {source.source_id} availability is negative")
        parse_date(source.received_on, field="received_on")
    available = sum(source.available_cents for source in sources)
    waterfall_blockers = collect_blockers((
        (not sources, "no_refund_sources"),
        (amount_cents > available,
         f"refund_exceeds_available:{amount_cents}>{available}"),))
    if waterfall_blockers:
        return RefundVerdict(amount_cents, available, (),
                             blockers=tuple(waterfall_blockers))
    slices: list[RefundSlice] = []
    left = amount_cents
    for source in sorted(sources, key=_order):
        if not left:
            break
        taken = min(left, source.available_cents)
        if taken:
            slices.append(RefundSlice(
                source.source_id, source.payment_id, source.invoice_id,
                source.kind, taken, source.available_cents - taken))
            left -= taken
    return RefundVerdict(amount_cents, available, tuple(slices))
