"""Arrears ageing buckets with escalation stages side by side.

Ageing answers how old the money is; escalation answers what happens
next.  This view joins the two at one explicit ``as_of`` so a bucket
total can be read against the reminder stage that owns it, with the
same team and season filters applied to both halves.
"""

from __future__ import annotations

from seasonline.fees_escalation import escalation_report
from seasonline.planning_adapters import arrears_ageing_report
from seasonline.repository import Repository


def fees_ageing(
    repo: Repository, *, as_of: str, team_id: int | None = None,
    season_id: int | None = None) -> dict[str, object]:
    """Ageing buckets plus escalation summary for open balances."""
    ageing = arrears_ageing_report(
        repo, as_of=as_of, team_id=team_id, season_id=season_id)
    escalation = escalation_report(repo, as_of=as_of)
    raw_invoices = escalation["invoices"]
    invoices: list[dict[str, object]] = (
        [fees_row for fees_row in raw_invoices if isinstance(fees_row, dict)]
        if isinstance(raw_invoices, list) else [])
    if team_id is not None:
        team_name = repo.get("team", team_id)["name"]
        invoices = [fees_row for fees_row in invoices
                    if fees_row["team_name"] == team_name]
    if season_id is not None:
        season_invoice_ids = {
            int(fees_row["id"]) for fees_row in repo.store.query(
                "SELECT id FROM invoices WHERE season_id = ?", (season_id,))}
        invoices = [fees_row for fees_row in invoices
                    if int(str(fees_row["invoice_id"])) in season_invoice_ids]
    stages: dict[str, dict[str, int]] = {}
    for fees_row in invoices:
        stage_name = str(fees_row["stage"])
        tally = stages.setdefault(
            stage_name, {"invoices": 0, "balance_cents": 0})
        tally["invoices"] += 1
        tally["balance_cents"] += int(str(fees_row["balance_cents"]))
    return {"as_of": as_of, "team_id": team_id, "season_id": season_id,
            "ageing": ageing, "stages": stages,
            "open_balance_cents": ageing["total_cents"],
            "escalated_cents": sum(
                tally["balance_cents"] for stage_name, tally in stages.items()
                if stage_name not in ("current", "reminder"))}
