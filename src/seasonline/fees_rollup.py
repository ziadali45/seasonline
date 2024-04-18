"""Team versus player fee roll-up for one season.

Team invoices and player invoices are totalled separately, then
player invoices roll up to the player's approved team in the season
so a club sees its full exposure.  Players with no approved
registration stay in an explicit unassigned bucket rather than being
dropped, and every bucket reconciles to the season invoice totals.
"""

from __future__ import annotations

from seasonline.repository import Repository
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    INVOICE_PLAYER_LEFT_JOIN,
    INVOICE_TEAM_LEFT_JOIN,
    REGISTRATION_TEAM_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import as_of_date

_OPEN = ("issued", "part-paid", "overdue")
_FIELDS = ("invoices", "billed_cents", "paid_cents", "credited_cents",
           "balance_cents", "overdue_cents")


def _blank() -> dict[str, int]:
    return dict.fromkeys(_FIELDS, 0)


def _add(bucket: dict[str, int], invoice: Row, as_of: str) -> None:
    bucket["invoices"] += 1
    bucket["billed_cents"] += int(invoice["total_cents"] or 0)
    bucket["paid_cents"] += int(invoice["paid_cents"] or 0)
    bucket["credited_cents"] += int(invoice["credited_cents"] or 0)
    bucket["balance_cents"] += int(invoice["balance_cents"] or 0)
    if invoice["status"] in _OPEN and str(invoice["due_on"]) < as_of:
        bucket["overdue_cents"] += int(invoice["balance_cents"] or 0)


def _combined(first: dict[str, int], second: dict[str, int]) -> dict[str, int]:
    return {field: first[field] + second[field] for field in _FIELDS}


def season_fee_rollup( repo: Repository, *, season_id: int, as_of: str) -> dict[str, object]:
    """Billed, paid, credited, balance and overdue by party kind."""
    rollup_day = as_of_date(as_of)
    _rollup_season = repo.get("season", season_id)
    player_team = {
        int(row["player_id"]): (int(row["team_id"]), str(row["team_name"]))
        for row in repo.store.query(
            "SELECT r.player_id, r.team_id, t.name AS team_name"
            " FROM registrations r" + REGISTRATION_TEAM_JOIN
            + APPROVED_SEASON_REGISTRATIONS +
            " ORDER BY r.id", (season_id,))}
    invoices = repo.store.query(
        "SELECT i.*, t.name AS team_name, p.full_name AS player_name"
        " FROM invoices i" + INVOICE_TEAM_LEFT_JOIN
        + INVOICE_PLAYER_LEFT_JOIN +
        " WHERE i.season_id = ? AND i.status NOT IN ('draft','void')"
        " ORDER BY i.id", (season_id,))
    team_totals, player_totals, unassigned = _blank(), _blank(), _blank()
    names: dict[int, str] = {}
    team_buckets: dict[int, dict[str, int]] = {}
    player_buckets: dict[int, dict[str, int]] = {}
    for row in invoices:
        if row["team_id"] is not None:
            _add(team_totals, row, rollup_day.isoformat())
            team_id = int(row["team_id"])
            names[team_id] = str(row["team_name"])
            _add(team_buckets.setdefault(team_id, _blank()), row,
                 rollup_day.isoformat())
        if row["player_id"] is not None:
            _add(player_totals, row, rollup_day.isoformat())
            home = player_team.get(int(row["player_id"]))
            if home is None:
                _add(unassigned, row, rollup_day.isoformat())
            if home is not None:
                names[home[0]] = home[1]
                _add(player_buckets.setdefault(home[0], _blank()), row,
                     rollup_day.isoformat())
    teams = [{
        "team_id": team_id, "team_name": names[team_id],
        "team": team_buckets.get(team_id, _blank()),
        "players": player_buckets.get(team_id, _blank()),
        "combined": _combined(team_buckets.get(team_id, _blank()),
                              player_buckets.get(team_id, _blank()))}
        for team_id in sorted(names, key=lambda item: names[item])]
    return {"season_id": season_id, "as_of": rollup_day.isoformat(),
            "teams": teams,
            "team_totals": team_totals, "player_totals": player_totals,
            "unassigned_players": unassigned,
            "season_totals": _combined(team_totals, player_totals)}
