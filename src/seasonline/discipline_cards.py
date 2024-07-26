"""Card accumulation: yellow-card bans earned, issued, outstanding.

Split from ``discipline_views`` at the card seam: suspension
scope and sanction preview stay there, while the accumulation
verdict and its idempotent ban application live here.
``discipline_views`` re-exports the public name.
"""

from __future__ import annotations

from seasonline.discipline_tariff import assess_cards
from seasonline.errors import InputError
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import EVENT_FIXTURE_JOIN, FIXTURE_DIVISION_JOIN
from seasonline.timeutil import parse_date


@atomic("card_accumulation_apply")
def player_card_accumulation(repo: Repository, player_id: int, *,
                             season_id: int, threshold: int = 5,
                             apply: bool = False, on: str | None = None,
                             actor: str = "", at: str = "") -> dict[str, object]:
    """Yellow-card accumulation verdict, optionally applying the ban.

    Every ``threshold`` yellows in the season earns a one-match ban.
    Bans already issued by this verb carry the ``card accumulation``
    marker and subtract from those earned, so applying twice never
    bans twice for the same cards.  Red-card bans are reported but
    not re-applied: they arise from their own cases.  Applying
    requires an explicit ``on`` date for the suspension start.
    """
    accumulation_player = repo.get("player", player_id)
    accumulation_season = repo.get("season", season_id)
    card_counts = repo.store.query_one(
        "SELECT SUM(e.event_type = 'yellow-card') AS yellows,"
        " SUM(e.event_type = 'red-card') AS reds FROM match_events e"
        + EVENT_FIXTURE_JOIN
        + FIXTURE_DIVISION_JOIN +
        " WHERE e.player_id = ? AND d.season_id = ? AND e.status != 'void'"
        " AND e.event_type IN ('yellow-card','red-card')",
        (player_id, season_id)) or {}
    yellows = int(card_counts.get("yellows") or 0)
    reds = int(card_counts.get("reds") or 0)
    issued = repo.store.scalar_int(
        "SELECT COALESCE(SUM(matches_banned), 0) FROM suspensions"
        " WHERE player_id = ? AND reason LIKE 'card accumulation%'",
        (player_id,))
    assessment = assess_cards(yellows, reds, yellow_bans_served=issued,
                              yellow_threshold=threshold)
    created_case = None
    created_suspension = None
    if apply and assessment.yellow_bans:
        if not on:
            raise InputError("accumulation_date_required",
                             "applying a ban needs an --on date")
        applied_on = parse_date(on, field="on").isoformat()
        team_row = repo.store.query_one(
            "SELECT team_id FROM registrations WHERE player_id = ?"
            " AND season_id = ? AND status = 'approved'"
            " ORDER BY id DESC LIMIT 1", (player_id, season_id))
        created_case = repo.create(
            "discipline-case",
            {"player_id": player_id,
             "team_id": team_row["team_id"] if team_row else None,
             "offence": "dissent", "reported_on": applied_on,
             "description": f"card accumulation: {yellows} yellows"},
            actor=actor, at=at, status="decided")
        created_suspension = repo.create(
            "suspension",
            {"player_id": player_id, "case_id": created_case["id"],
             "starts_on": applied_on, "matches_banned": assessment.yellow_bans,
             "reason": f"card accumulation: {yellows} yellows"},
            actor=actor, at=at, status="active")
    return {"player_id": player_id, "player": accumulation_player["full_name"],
            "season_id": season_id, "season": accumulation_season["name"],
            "threshold": threshold, "yellows": yellows, "reds": reds,
            "yellow_bans_earned": yellows // threshold if threshold else 0,
            "yellow_bans_issued": issued,
            "yellow_bans_outstanding": assessment.yellow_bans,
            "red_bans": assessment.red_bans,
            "total_ban_matches": assessment.total_ban_matches,
            "fine_cents": assessment.fine_cents,
            "yellows_remainder": assessment.yellows_remainder,
            "cards_to_next_ban": assessment.cards_to_next_ban,
            "applied": created_suspension is not None,
            "created_case_id": created_case["id"] if created_case else None,
            "created_suspension_id": (created_suspension["id"]
                                      if created_suspension else None)}


