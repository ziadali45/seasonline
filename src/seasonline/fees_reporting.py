"""Computed fees reporting views: collection, concentration, horizon.

Money is USD integer cents throughout and every reading is taken at
an explicit ``as_of`` date.  Pure assessors judge plain invoice facts
first, then repository adapters gather the stored invoices they need;
no reporting row is stored.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _fees_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict

COLLECTION_BUCKETS = ("current", "overdue_1_30", "overdue_31_60",
                      "overdue_61_90", "overdue_90_plus")


class InvoiceFacts(NamedTuple):
    """Stored money facts for one invoice on a fees board."""

    board_invoice_id: int  # invoice judged on the board
    due_on: date  # date the invoice falls due
    total_cents: int  # billed total in USD cents
    paid_cents: int  # cash paid against the invoice
    credited_cents: int  # credit applied against the invoice
    balance_cents: int  # balance still owing


@_fees_dataclass(slots=True, frozen=True)
class CollectionBucket:
    """One ageing bucket of the collection curve."""

    bucket_name: str  # current or an overdue ageing bucket
    invoice_count: int  # invoices landing in this bucket
    billed_cents: int  # billed total in this bucket
    collected_cents: int  # paid plus credited in this bucket
    balance_cents: int  # balance still owing in this bucket
    collection_basis_points: int  # collected share of billed, floored


@_fees_dataclass(frozen=True, slots=True)
class CollectionCurve(BlockerVerdict):
    """Collection curve: how much billed money has actually landed."""

    buckets: tuple[CollectionBucket, ...]
    billed_cents: int  # billed across every bucket
    collected_cents: int  # collected across every bucket
    balance_cents: int  # balance across every bucket
    collection_basis_points: int  # overall collected share of billed
    oldest_balance_cents: int  # balance in the 90-plus bucket


def _collection_bucket_name(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "overdue_1_30"
    if days_overdue <= 60:
        return "overdue_31_60"
    if days_overdue <= 90:
        return "overdue_61_90"
    return "overdue_90_plus"


def assess_collection_curve(*, as_of: date,
                            invoices: Iterable[InvoiceFacts]) -> CollectionCurve:
    """Bucket invoices by days overdue at ``as_of`` and total the curve.

    Collected means paid plus credited -- both settle billed money --
    and the collection rate is collected over billed in basis points,
    floored, with raw cents beside it.  A balance in the 90-plus
    bucket is a blocker: that money is no longer merely late.
    """
    bucket_rows: dict[str, list[InvoiceFacts]] = {
        name: [] for name in COLLECTION_BUCKETS}
    for invoice in invoices:  # bucket every issued invoice
        require_input(invoice.total_cents >= 0, "collection_total",
                      "invoice total must not be negative")
        require_input(invoice.paid_cents >= 0, "collection_paid",
                      "invoice paid amount must not be negative")
        require_input(invoice.credited_cents >= 0, "collection_credited",
                      "invoice credited amount must not be negative")
        require_input(invoice.balance_cents >= 0, "collection_balance",
                      "invoice balance must not be negative")
        require_input(invoice.paid_cents + invoice.credited_cents
                      + invoice.balance_cents == invoice.total_cents,
                      "collection_identity",
                      "paid plus credited plus balance must equal total")
        bucket_rows[_collection_bucket_name(
            (as_of - invoice.due_on).days)].append(invoice)
    buckets: list[CollectionBucket] = []
    for bucket_name in COLLECTION_BUCKETS:
        rows = bucket_rows[bucket_name]
        billed = sum(row.total_cents for row in rows)
        collected = sum(row.paid_cents + row.credited_cents for row in rows)
        buckets.append(CollectionBucket(
            bucket_name=bucket_name, invoice_count=len(rows),
            billed_cents=billed, collected_cents=collected,
            balance_cents=sum(row.balance_cents for row in rows),
            collection_basis_points=basis_points_of(collected, billed)))
    total_billed = sum(bucket.billed_cents for bucket in buckets)
    total_collected = sum(bucket.collected_cents for bucket in buckets)
    oldest_balance = buckets[-1].balance_cents
    curve_blockers = (("collection_overdue_90_plus",)
                      if oldest_balance > 0 else ())
    return CollectionCurve(
        buckets=tuple(buckets), billed_cents=total_billed,
        collected_cents=total_collected,
        balance_cents=sum(bucket.balance_cents for bucket in buckets),
        collection_basis_points=basis_points_of(total_collected, total_billed),
        oldest_balance_cents=oldest_balance, blockers=curve_blockers)


def season_collection(repo: Repository, season_id: int, *,
                      as_of: str) -> dict[str, object]:  # collection board
    """Collection curve for one season's issued invoices at ``as_of``.

    Draft and void invoices leave the curve -- nothing was billed --
    while written-off invoices stay, their balance credited away, so
    the curve still reconciles to everything ever issued.
    """
    collection_season = repo.get("season", season_id)
    collection_day = as_of_date(as_of)
    invoice_rows = repo.store.query(
        "SELECT id, due_on, total_cents, paid_cents, credited_cents,"
        " balance_cents FROM invoices WHERE season_id = ?"
        " AND status NOT IN ('draft','void') ORDER BY due_on, id",
        (season_id,))  # one bound season for the curve
    curve = assess_collection_curve(
        as_of=collection_day, invoices=[InvoiceFacts(
            board_invoice_id=int(row["id"]),
            due_on=parse_date(str(row["due_on"]), field="due_on"),
            total_cents=int(row["total_cents"] or 0),
            paid_cents=int(row["paid_cents"] or 0),
            credited_cents=int(row["credited_cents"] or 0),
            balance_cents=int(row["balance_cents"] or 0))
            for row in invoice_rows])
    curve_board: dict[str, object] = {
        "season_id": season_id, "season": collection_season["name"],
        "as_of": collection_day.isoformat(),
        "billed_cents": curve.billed_cents,
        "collected_cents": curve.collected_cents,
        "balance_cents": curve.balance_cents,
        "collection_basis_points": curve.collection_basis_points,
        "oldest_balance_cents": curve.oldest_balance_cents,
        "blockers": list(curve.blockers),  # 90-plus balance blocker
        "buckets": [{
            "bucket": bucket.bucket_name,
            "invoice_count": bucket.invoice_count,
            "billed_cents": bucket.billed_cents,
            "collected_cents": bucket.collected_cents,
            "balance_cents": bucket.balance_cents,
            "collection_basis_points": bucket.collection_basis_points}
            for bucket in curve.buckets],
    }
    return curve_board
