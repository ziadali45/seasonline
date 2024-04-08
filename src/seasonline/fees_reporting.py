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
from seasonline.sql_shapes import INVOICE_PLAYER_LEFT_JOIN, INVOICE_TEAM_LEFT_JOIN
from seasonline.store import Row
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


def _season_invoice_rows(repo: Repository, season_id: int, *,
                         open_only: bool = False) -> list[Row]:
    """Issued invoice rows for a season, optionally open balances only."""
    open_clause = " AND balance_cents > 0" if open_only else ""
    invoice_query_rows = repo.store.query(
        "SELECT id, due_on, total_cents, paid_cents, credited_cents,"
        " balance_cents FROM invoices WHERE season_id = ?" + open_clause
        + " AND status NOT IN ('draft','void') ORDER BY due_on, id",
        (season_id,))  # bound season for invoice rows
    return invoice_query_rows


def _invoice_facts(rows: Iterable[Row]) -> list[InvoiceFacts]:
    """Stored invoice rows as board facts, one spelling for every view."""
    return [InvoiceFacts(
        board_invoice_id=int(row["id"]),
        due_on=parse_date(str(row["due_on"]), field="due_on"),
        total_cents=int(row["total_cents"] or 0),
        paid_cents=int(row["paid_cents"] or 0),
        credited_cents=int(row["credited_cents"] or 0),
        balance_cents=int(row["balance_cents"] or 0))
        for row in rows]


def season_collection(repo: Repository, season_id: int, *,
                      as_of: str) -> dict[str, object]:  # collection board
    """Collection curve for one season's issued invoices at ``as_of``.

    Draft and void invoices leave the curve -- nothing was billed --
    while written-off invoices stay, their balance credited away, so
    the curve still reconciles to everything ever issued.
    """
    collection_season = repo.get("season", season_id)
    collection_day = as_of_date(as_of)
    invoice_rows = _season_invoice_rows(repo, season_id)  # one bound season for the curve
    curve = assess_collection_curve(
        as_of=collection_day, invoices=_invoice_facts(invoice_rows))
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


class PartyBalance(NamedTuple):
    """One party's billed and owing totals on the concentration board."""

    party_key: str  # stable party key, e.g. team:3 or player:9
    party_name: str  # display name carried into the board
    billed_cents: int  # billed to this party in USD cents
    balance_cents: int  # balance this party still owes


@_fees_dataclass(slots=True, frozen=True, eq=True)
class PayerConcentrationLine:
    """One party's share of the season balance."""

    party_key: str  # stable party key carried through
    party_name: str  # party display name
    balance_cents: int  # balance this party owes
    share_basis_points: int  # share of total balance, floored
    cumulative_basis_points: int  # running share down the ranking


@_fees_dataclass(frozen=True, slots=True, eq=True)
class PayerConcentration(BlockerVerdict):
    """How concentrated the season's outstanding balance is."""

    concentration_lines: tuple[PayerConcentrationLine, ...]
    payer_count: int  # parties carrying a balance
    total_balance_cents: int  # balance across every party
    top_share_basis_points: int  # share held by the top parties
    herfindahl_basis_points: int  # sum of squared shares, scaled


def assess_payer_concentration(
        *, parties: Iterable[PartyBalance], top_n: int = 3,
        concentration_threshold_basis_points: int = 5000
        ) -> PayerConcentration:
    """Rank parties by balance and measure concentration risk.

    Shares are floored basis points of the total balance; the
    Herfindahl figure sums squared shares scaled back to basis
    points, so one party owing everything reads 10000 and an even
    spread reads low.  When the top ``top_n`` parties hold more
    than the threshold share, the board blocks: collection depends
    on too few payers.
    """
    require_input(top_n >= 1, "concentration_top_n",
                  "top party count must be positive")
    require_input(0 <= concentration_threshold_basis_points <= 10000,
                  "concentration_threshold",
                  "concentration threshold must lie in 0..10000")
    owing = [party for party in parties if party.balance_cents > 0]
    for party in parties:
        require_input(party.billed_cents >= 0, "concentration_billed",
                      "party billed amount must not be negative")
        require_input(party.balance_cents >= 0, "concentration_balance",
                      "party balance must not be negative")
    ranked = sorted(owing, key=lambda party: (-party.balance_cents,
                                              party.party_key))
    total_balance = sum(party.balance_cents for party in ranked)
    concentration_lines: list[PayerConcentrationLine] = []
    cumulative = 0
    for party in ranked:
        share = basis_points_of(party.balance_cents, total_balance)
        cumulative += share
        concentration_lines.append(PayerConcentrationLine(
            party_key=party.party_key, party_name=party.party_name,
            balance_cents=party.balance_cents, share_basis_points=share,
            cumulative_basis_points=cumulative))
    top_share = sum(line.share_basis_points
                    for line in concentration_lines[:top_n])
    herfindahl = sum(line.share_basis_points ** 2
                     for line in concentration_lines) // 10000
    concentration_blockers = (
        ("payer_concentration_high",)
        if total_balance > 0
        and top_share > concentration_threshold_basis_points else ())
    return PayerConcentration(
        concentration_lines=tuple(concentration_lines),
        payer_count=len(ranked), total_balance_cents=total_balance,
        top_share_basis_points=top_share,
        herfindahl_basis_points=herfindahl,
        blockers=concentration_blockers)


def season_payer_concentration(repo: Repository, season_id: int, *,
                               as_of: str, top_n: int = 3
                               ) -> dict[str, object]:  # concentration board
    """Payer concentration for one season at ``as_of``.

    Invoices issued after ``as_of`` leave the board, so the reading
    is the balance picture a secretary faced on that date; team and
    player invoices rank together under stable party keys.
    """
    concentration_season = repo.get("season", season_id)
    concentration_day = as_of_date(as_of)
    party_rows = repo.store.query(
        "SELECT CASE WHEN i.team_id IS NOT NULL"
        " THEN 'team:' || i.team_id ELSE 'player:' || i.player_id END"
        " AS party_key,"
        " COALESCE(t.name, p.full_name, 'unassigned') AS party_name,"
        " SUM(i.total_cents) AS billed_cents,"
        " SUM(i.balance_cents) AS balance_cents"
        " FROM invoices i" + INVOICE_TEAM_LEFT_JOIN + INVOICE_PLAYER_LEFT_JOIN
        + " WHERE i.season_id = ? AND i.issued_on <= ?"
        " AND i.status NOT IN ('draft','void')"
        " GROUP BY party_key, party_name ORDER BY balance_cents DESC",
        (season_id, concentration_day.isoformat()))
    concentration = assess_payer_concentration(
        top_n=top_n, parties=[PartyBalance(
            party_key=str(row["party_key"]),
            party_name=str(row["party_name"]),
            billed_cents=int(row["billed_cents"] or 0),
            balance_cents=int(row["balance_cents"] or 0))  # party balance
            for row in party_rows])
    concentration_board: dict[str, object] = {
        "season_id": season_id, "season": concentration_season["name"],
        "as_of": concentration_day.isoformat(), "top_n": top_n,
        "payer_count": concentration.payer_count,
        "total_balance_cents": concentration.total_balance_cents,
        "top_share_basis_points": concentration.top_share_basis_points,
        "herfindahl_basis_points": concentration.herfindahl_basis_points,
        "blockers": list(concentration.blockers),  # concentration blocker
        "parties": [{
            "party_key": line.party_key, "party": line.party_name,
            "balance_cents": line.balance_cents,
            "share_basis_points": line.share_basis_points,
            "cumulative_basis_points": line.cumulative_basis_points}
            for line in concentration.concentration_lines],
    }
    return concentration_board


@_fees_dataclass(slots=True, frozen=True, eq=False)
class DueHorizonBucket:
    """One weekly bucket of the due horizon."""

    horizon_bucket: str  # overdue, week_1..week_4 or beyond_horizon
    horizon_invoice_count: int  # invoices falling in this bucket
    horizon_balance_cents: int  # balance falling due in this bucket


@_fees_dataclass(frozen=True, slots=True, eq=False)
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
    horizon_invoice_rows = _season_invoice_rows(
        repo, season_id, open_only=True)
    horizon = assess_due_horizon(
        as_of=horizon_day, horizon_days=horizon_days,
        invoices=_invoice_facts(horizon_invoice_rows))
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
