"""Fees due horizon: what falls due, week by week, from a date.

Split from ``fees_reporting`` together with the shared invoice
facts every fees board reads, so collection, concentration and
horizon judge the same stored rows through one spelling.  Money is
USD integer cents, readings are taken at an explicit ``as_of``,
overdue balances are a blocker rather than part of the horizon,
and ``fees_reporting`` re-exports these names for its callers.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _horizon_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


class InvoiceFacts(NamedTuple):
    """Stored money facts for one invoice on a fees board."""

    board_invoice_id: int  # invoice judged on the board
    due_on: date  # date the invoice falls due
    total_cents: int  # billed total in USD cents
    paid_cents: int  # cash paid against the invoice
    credited_cents: int  # credit applied against the invoice
    balance_cents: int  # balance still owing



def season_invoice_rows(repo: Repository, season_id: int, *,
                         open_only: bool = False) -> list[Row]:
    """Issued invoice rows for a season, optionally open balances only."""
    open_clause = " AND balance_cents > 0" if open_only else ""
    invoice_query_rows = repo.store.query(
        "SELECT id, due_on, total_cents, paid_cents, credited_cents,"
        " balance_cents FROM invoices WHERE season_id = ?" + open_clause
        + " AND status NOT IN ('draft','void') ORDER BY due_on, id",
        (season_id,))  # bound season for invoice rows
    return invoice_query_rows


def invoice_facts(rows: Iterable[Row]) -> list[InvoiceFacts]:
    """Stored invoice rows as board facts, one spelling for every view."""
    return [InvoiceFacts(
        board_invoice_id=int(row["id"]),
        due_on=parse_date(str(row["due_on"]), field="due_on"),
        total_cents=int(row["total_cents"] or 0),
        paid_cents=int(row["paid_cents"] or 0),
        credited_cents=int(row["credited_cents"] or 0),
        balance_cents=int(row["balance_cents"] or 0))
        for row in rows]



@_horizon_dataclass(slots=True, frozen=True, eq=False)
class DueHorizonBucket:
    """One weekly bucket of the due horizon."""

    horizon_bucket: str  # overdue, week_1..week_4 or beyond_horizon
    horizon_invoice_count: int  # invoices falling in this bucket
    horizon_balance_cents: int  # balance falling due in this bucket


@_horizon_dataclass(frozen=True, slots=True, eq=False)
class DueHorizon(BlockerVerdict):
    """What falls due, week by week, from the reading date."""

    horizon_buckets: tuple[DueHorizonBucket, ...]
    horizon_days: int  # horizon length the board was read over
    due_within_horizon_cents: int  # balance due inside the horizon
    overdue_balance_cents: int  # balance already past due
    largest_due_cents: int  # largest single balance on the board
    next_due_on: date | None  # earliest future due date with a balance


HORIZON_BUCKETS = ("overdue", "week_1", "week_2", "week_3", "week_4",
                   "beyond_horizon")


def assess_due_horizon(*, as_of: date, invoices: Iterable[InvoiceFacts],
                       horizon_days: int = 28) -> DueHorizon:
    """Bucket open balances by when they fall due from ``as_of``.

    Overdue balances are their own bucket and a blocker -- they are
    not part of the horizon, they are already late.  Future balances
    land in weekly buckets inside ``horizon_days`` and beyond it;
    settled invoices (zero balance) leave the board entirely.
    """
    require_input(horizon_days >= 1, "horizon_days",
                  "due horizon must be at least one day")
    horizon_rows: dict[str, list[InvoiceFacts]] = {
        name: [] for name in HORIZON_BUCKETS}
    open_invoices = [invoice for invoice in invoices
                     if invoice.balance_cents > 0]
    for invoice in open_invoices:
        require_input(invoice.balance_cents >= 0, "horizon_balance",
                      "horizon invoice balance must not be negative")
        days_until_due = (invoice.due_on - as_of).days
        horizon_name = f"week_{min(max(days_until_due, 0) // 7 + 1, 4)}"
        if days_until_due < 0:
            horizon_name = "overdue"
        elif days_until_due > horizon_days:
            horizon_name = "beyond_horizon"
        horizon_rows[horizon_name].append(invoice)
    horizon_buckets = tuple(DueHorizonBucket(
        horizon_bucket=name, horizon_invoice_count=len(horizon_rows[name]),
        horizon_balance_cents=sum(
            row.balance_cents for row in horizon_rows[name]))
        for name in HORIZON_BUCKETS)
    overdue_balance = horizon_buckets[0].horizon_balance_cents
    future_due_dates = [invoice.due_on for invoice in open_invoices
                        if invoice.due_on >= as_of]
    return DueHorizon(
        horizon_buckets=horizon_buckets, horizon_days=horizon_days,
        due_within_horizon_cents=sum(
            bucket.horizon_balance_cents for bucket in horizon_buckets[1:5]),
        overdue_balance_cents=overdue_balance,
        largest_due_cents=max((invoice.balance_cents
                               for invoice in open_invoices), default=0),
        next_due_on=min(future_due_dates) if future_due_dates else None,
        blockers=(("due_horizon_overdue",) if overdue_balance > 0 else ()))


def season_due_horizon(repo: Repository, season_id: int, *, as_of: str,
                       horizon_days: int = 28) -> dict[str, object]:
    """Due horizon for one season's open invoices at ``as_of``."""
    horizon_season = repo.get("season", season_id)
    horizon_day = as_of_date(as_of)
    horizon_invoice_rows = season_invoice_rows(
        repo, season_id, open_only=True)
    horizon = assess_due_horizon(
        as_of=horizon_day, horizon_days=horizon_days,
        invoices=invoice_facts(horizon_invoice_rows))
    horizon_board: dict[str, object] = {
        "season_id": season_id, "season": horizon_season["name"],
        "as_of": horizon_day.isoformat(), "horizon_days": horizon_days,
        "due_within_horizon_cents": horizon.due_within_horizon_cents,
        "overdue_balance_cents": horizon.overdue_balance_cents,
        "largest_due_cents": horizon.largest_due_cents,
        "next_due_on": (horizon.next_due_on.isoformat()
                        if horizon.next_due_on else None),
        "blockers": list(horizon.blockers),  # overdue balance blocker
        "buckets": [{  # weekly horizon buckets
            "bucket": bucket.horizon_bucket,
            "invoice_count": bucket.horizon_invoice_count,
            "balance_cents": bucket.horizon_balance_cents}
            for bucket in horizon.horizon_buckets],
    }
    return horizon_board
