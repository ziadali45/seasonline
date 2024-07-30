"""Pure write-off judgement: may this balance be forgiven, by whom.

The domain workflow stores requests and moves money; this engine only
judges plain values.  A write-off is presentable exactly when the
invoice is open with a positive balance, the amount does not exceed
that balance, no other request is already open, and -- once decided --
the decider is not the requester and did not decide before the
request existed.  Separation of duties is a blocker, never a warning.
"""

from __future__ import annotations

from dataclasses import dataclass

from seasonline.errors import collect_blockers, require_input, require_positive
from seasonline.sql_shapes import OPEN_INVOICE_STATUSES
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict


@dataclass(slots=True, frozen=True, eq=True)  # write-off judgement
class WriteOffVerdict(BlockerVerdict):
    amount_cents: int  # write off verdict amount cents
    balance_cents: int
    remaining_cents: int
    full: bool


def assess_write_off(*, invoice_status: str, balance_cents: int,
                     amount_cents: int, reason: str, requested_by: str,
                     requested_on: str, open_requests: int = 0,
                     decided_by: str | None = None,
                     decided_on: str | None = None) -> WriteOffVerdict:
    """Judge one write-off request (and its decision, when supplied)."""
    require_positive(amount_cents, "write_off_amount",
                     f"write-off amount must be positive cents, got {amount_cents}")
    require_input(balance_cents >= 0, "write_off_balance",
                  f"invoice balance must not be negative, got {balance_cents}")
    require_input(open_requests >= 0, "write_off_open_requests",
                  f"open request count must not be negative, got {open_requests}")
    require_input(bool(reason.strip()), "write_off_reason",
                  "write-off reason must not be blank")
    require_input(bool(requested_by.strip()), "write_off_requester",
                  "write-off requester must not be blank")
    requested = parse_date(requested_on, field="requested_on")
    decided = (parse_date(decided_on, field="decided_on")
               if decided_on is not None else None)
    writeoff_blockers = collect_blockers((
        (invoice_status not in OPEN_INVOICE_STATUSES,
         f"invoice_not_open:{invoice_status}"),
        (balance_cents == 0, "balance_not_positive"),
        (amount_cents > balance_cents,
         f"amount_exceeds_balance:{amount_cents}>{balance_cents}"),
        (open_requests > 0, f"open_request_exists:{open_requests}"),
        (decided_by is not None
         and decided_by.strip() == requested_by.strip(),
         "approver_same_as_requester"),
        (decided is not None and decided < requested,
         f"decision_before_request:{decided_on}<{requested_on}"),))
    return WriteOffVerdict(
        amount_cents=amount_cents, balance_cents=balance_cents,
        remaining_cents=balance_cents - amount_cents,
        full=amount_cents == balance_cents and balance_cents > 0,
        blockers=tuple(writeoff_blockers))
