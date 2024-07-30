"""Deadline-day queue and registration-impact boards.

Split from ``transfer_adapters`` at the deadline seam: window, loan
and clause boards stay there, while the two boards judged at a
deadline or a signing live here with their engine imports at module
level.  ``transfer_adapters`` re-exports both names.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import REGISTRATION_PLAYER_JOIN
from seasonline.timeutil import age_on, parse_date
from seasonline.transfers_planning import deadline_day_queue, registration_impact

DeadlineBoard = dict[str, object]


def season_deadline_queue(repo: Repository, season_id: int, *,
                          deadline_on: str) -> DeadlineBoard:
    """Deadline-day deal queue for transfers requested that day.

    Gates read from stored rows: medical is a valid clearance,
    clearance is an approved registration at the selling team,
    paperwork is an effective date already recorded.  Deals
    requested earlier queue ahead within their readiness tier.
    """
    queue_season = repo.get("season", season_id)
    deadline = parse_date(deadline_on, field="deadline_on")
    deal_rows = repo.store.query(
        "SELECT tr.id, tr.requested_on,"
        " EXISTS (SELECT 1 FROM medical_clearances m"
        "  WHERE m.player_id = tr.player_id AND m.status = 'valid') AS medical,"
        " EXISTS (SELECT 1 FROM registrations r"
        "  WHERE r.player_id = tr.player_id AND r.team_id = tr.from_team_id"
        "  AND r.season_id = tr.season_id AND r.status = 'approved') AS cleared,"
        " (tr.effective_on IS NOT NULL) AS paperwork"
        " FROM transfers tr WHERE tr.season_id = ? AND tr.requested_on <= ?"
        " AND tr.status IN ('requested', 'approved') ORDER BY tr.id",
        (int(queue_season["id"]), deadline.isoformat()))
    if not deal_rows:
        raise RefusalError("queue_no_deals",
                           f"season {season_id} has no deals by {deadline_on}")
    deals = [(str(row["id"]),
              (deadline - parse_date(str(row["requested_on"]),
                                     field="requested_on")).days * 1440,
              bool(row["medical"]), bool(row["cleared"]),
              bool(row["paperwork"])) for row in deal_rows]
    queue = deadline_day_queue(deals)
    return {"season_id": int(queue_season["id"]), "deadline_on": deadline_on,
            "ready": sum(1 for entry in queue if entry.status == "ready"),
            "blocked": sum(1 for entry in queue if entry.status == "blocked"),
            "deals": [{"transfer_id": int(entry.deal_id),
                       "position": entry.position, "status": entry.status,
                       "missing_gates": list(entry.missing_gates)}
                      for entry in queue]}


def team_registration_impact(repo: Repository, team_id: int, *,
                             season_id: int, squad_limit: int = 25,
                             homegrown_minimum: int = 8,
                             incoming_homegrown: bool = False,
                             ) -> DeadlineBoard:
    """Squad and homegrown impact of one signing for a team.

    Homegrown reads as approved players aged at most 21 at the
    season start -- the pathway cohort the quota protects.
    """
    impact_team = repo.get("team", team_id)
    impact_season = repo.get("season", season_id)
    season_start = parse_date(str(impact_season["starts_on"]), field="starts_on")
    squad_rows = repo.store.query(
        "SELECT p.date_of_birth" + REGISTRATION_PLAYER_JOIN
        + " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'",
        (team_id, int(impact_season["id"])))
    homegrown = sum(1 for row in squad_rows
                    if age_on(parse_date(str(row["date_of_birth"])),
                              season_start) <= 21)
    impact = registration_impact(
        len(squad_rows), squad_limit, homegrown, homegrown_minimum,
        incoming_homegrown=incoming_homegrown)
    return {"team_id": team_id, "team": impact_team["name"],
            "season_id": int(impact_season["id"]),
            "size_before": impact.size_before, "size_after": impact.size_after,
            "homegrown_before": impact.homegrown_before,
            "homegrown_after": impact.homegrown_after,
            "slots_free_after": impact.slots_free_after,
            "homegrown_shortfall_after": impact.homegrown_shortfall_after,
            "compliant_before": impact.compliant_before,
            "compliant_after": impact.compliant_after}
