"""Mid-season join proration: exact cents for the remaining season.

The full fee is split between elapsed and remaining season days by
the largest-remainder allocation home in ``money.py``, so the
prorated charge plus the elapsed share always equals the schedule
amount to the cent.  Joining on or before the season start pays the
full fee; joining after the season end refuses rather than silently
charging zero.
"""

from __future__ import annotations

from seasonline.domain_fees import issue_schedule_invoice
from seasonline.errors import InputError, RefusalError, require_status
from seasonline.money import allocate_cents, split_cents
from seasonline.repository import Repository, atomic
from seasonline.timeutil import parse_date


def prorated_fee(amount_cents: int, *, season_starts_on: str,
                 season_ends_on: str, joined_on: str) -> dict[str, object]:
    """Prorated charge for joining on ``joined_on``; exact cents."""
    if amount_cents < 0:
        raise InputError("proration_amount", "fee amount must not be negative")
    starts = parse_date(season_starts_on, field="season_starts_on")
    ends = parse_date(season_ends_on, field="season_ends_on")
    joined = parse_date(joined_on, field="joined_on")
    if ends < starts:
        raise InputError("proration_season", "season ends before it starts")
    if joined > ends:
        raise RefusalError(
            "join_after_season",
            f"joined {joined_on} after season end {season_ends_on}")
    total_days = (ends - starts).days + 1
    elapsed_days = max(0, (joined - starts).days)
    remaining_days = total_days - elapsed_days
    due, elapsed_share = allocate_cents(
        amount_cents, [remaining_days, elapsed_days])
    return {"amount_cents": amount_cents, "due_cents": due,
            "elapsed_cents": elapsed_share, "total_days": total_days,
            "elapsed_days": elapsed_days, "remaining_days": remaining_days,
            "joined_on": joined_on, "full_fee": elapsed_days == 0}


@atomic("prorate_join_fee")
def prorate_join_fee(
    repo: Repository, *, fee_schedule_id: int, joined_on: str,
    issued_on: str, actor: str, at: str, team_id: int | None = None,
    player_id: int | None = None) -> dict[str, object]:
    """Invoice one late joiner the prorated share of a fee schedule."""
    join_schedule = repo.get("fee-schedule", fee_schedule_id)
    require_status(join_schedule, ("active",), "schedule_not_active",
                   "fee schedule")
    applies_to = str(join_schedule["applies_to"])
    party_id = team_id if applies_to == "team" else player_id
    other_id = player_id if applies_to == "team" else team_id
    if party_id is None or other_id is not None:
        raise InputError(
            "proration_party",
            f"schedule applies to {applies_to}s; name exactly one {applies_to}")
    party = repo.get(applies_to, party_id)
    season = repo.get("season", int(join_schedule["season_id"]))
    proration = prorated_fee(
        int(join_schedule["amount_cents"]),
        season_starts_on=str(season["starts_on"]),
        season_ends_on=str(season["ends_on"]), joined_on=joined_on)
    column = "team_id" if applies_to == "team" else "player_id"
    already = repo.store.query_one(
        f"SELECT id FROM invoices WHERE fee_schedule_id = ? AND {column} = ?"
        " AND status != 'void'", (fee_schedule_id, party_id))
    if already is not None:
        raise RefusalError(
            "proration_already_invoiced",
            f"{applies_to} already invoiced under this schedule")
    shares = split_cents(int(str(proration["due_cents"])),
                         int(join_schedule["instalments"]))
    issued = issue_schedule_invoice(
        repo, join_schedule,
        party_name=str(party.get("name") or party.get("full_name")),
        shares=shares, description=f"{join_schedule['name']} prorated",
        line_label=f"{join_schedule['name']} prorated instalment",
        issued_on=issued_on, actor=actor, at=at,
        team_id=team_id, player_id=player_id)
    return {"invoice": issued, "proration": proration,
            "instalments_cents": shares}
