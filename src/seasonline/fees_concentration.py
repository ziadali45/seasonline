"""Payer concentration: how much of the balance the top parties hold.

Split from ``fees_reporting``: the collection curve stays there,
while the concentration assessor and its repository adapter live
here.  Money is USD integer cents, shares basis points floored
once; ``fees_reporting`` re-exports these names lazily for its
existing callers.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _concentration_dataclass
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import INVOICE_PLAYER_LEFT_JOIN, INVOICE_TEAM_LEFT_JOIN
from seasonline.timeutil import as_of_date
from seasonline.verdicts import BlockerVerdict


class PartyBalance(NamedTuple):
    """One party's billed and owing totals on the concentration board."""

    party_key: str  # stable party key, e.g. team:3 or player:9
    party_name: str  # display name carried into the board
    billed_cents: int  # billed to this party in USD cents
    balance_cents: int  # balance this party still owes


@_concentration_dataclass(slots=True, frozen=True, eq=True)
class PayerConcentrationLine:
    """One party's share of the season balance."""

    party_key: str  # stable party key carried through
    party_name: str  # party display name
    balance_cents: int  # balance this party owes
    share_basis_points: int  # share of total balance, floored
    cumulative_basis_points: int  # running share down the ranking


@_concentration_dataclass(frozen=True, slots=True, eq=True)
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

