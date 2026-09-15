"""Live discipline views: suspension scope, sanctions and appeals.

Computed from stored cases, suspensions, events and fixtures at
explicit dates.  The pure tariff/appeal engines own pricing and
deadline arithmetic; these adapters feed them stored history.
Card accumulation lives in ``discipline_cards`` and is re-exported.
"""

from __future__ import annotations

from seasonline import discipline_tariff
from seasonline.discipline_appeals import plea_discount
from seasonline.discipline_cards import player_card_accumulation
from seasonline.domain_discipline import BAN_BY_OFFENCE
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    SUSPENSION_CASE_JOINS,
    active_suspension_clause,
)
from seasonline.timeutil import parse_date

__all__ = ["player_card_accumulation"]


def _player_team_fixtures(repo: Repository, player_id: int, *,
                          statuses: tuple[str, str], on: str,
                          upcoming: bool) -> list[dict[str, object]]:
    """Player's approved-team fixtures in two statuses around ``on``.

    Played/forfeited fixtures up to ``on`` measure serving;
    scheduled/confirmed after ``on`` name the next counting fixture.
    Status pairs are fixed call-site literals, bound as parameters.
    """
    comparison = ">" if upcoming else "<="
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on, f.division_id, f.status"
        " FROM fixtures f JOIN registrations r"
        "   ON r.team_id IN (f.home_team_id, f.away_team_id)"
        " WHERE r.player_id = ? AND r.status = 'approved'"
        f" AND f.status IN (?, ?) AND f.scheduled_on {comparison} ?"
        " ORDER BY f.scheduled_on, f.id",
        (player_id, statuses[0], statuses[1], on))


def player_suspension_scope(repo: Repository, player_id: int, *, on: str) -> dict[str, object]:
    """Active suspensions with competition scope and serving detail.

    A suspension from a case tied to a fixture serves only in that
    fixture's division; one with no case fixture serves everywhere.
    Served matches are the player's approved team's played/forfeited
    fixtures in scope on or after the suspension start and on or
    before ``on`` -- postponed or scheduled fixtures never decrement
    the counter.  ``remaining`` floors at zero with ``over_served``
    flagged when more counting fixtures were played than banned.
    ``projected_served_on`` walks the scheduled counting fixtures in
    scope: it is the date of the fixture that would complete the ban
    if every scheduled fixture is played, or ``None`` when the
    calendar does not yet hold enough counting fixtures -- never a
    guessed return date.  ``serving_drift`` flags a stored counter
    that disagrees with the recomputed served count.
    """
    scope_day = parse_date(on, field="on")
    suspended_player = repo.get("player", player_id)
    scoped_suspensions = repo.store.query(
        "SELECT s.id AS suspension_id, s.case_id, s.starts_on, s.ends_on,"
        " s.matches_banned, s.matches_served, s.reason,"
        " c.offence, c.fixture_id AS offence_fixture_id, cf.division_id AS scope_division_id,"
        " d.name AS scope_division"
        " FROM suspensions s" + SUSPENSION_CASE_JOINS
        + " LEFT JOIN divisions d ON d.id = cf.division_id"
        " WHERE s.player_id = ? AND " + active_suspension_clause("s")
        + " ORDER BY s.starts_on, s.id",
        (player_id, scope_day.isoformat(), scope_day.isoformat()))
    played_fixtures = _player_team_fixtures(
        repo, player_id, statuses=("played", "forfeited"),
        on=scope_day.isoformat(), upcoming=False)
    upcoming_fixtures = _player_team_fixtures(
        repo, player_id, statuses=("scheduled", "confirmed"),
        on=scope_day.isoformat(), upcoming=True)
    details: list[dict[str, object]] = []
    total_remaining = 0
    for suspension in scoped_suspensions:
        scope_value = suspension["scope_division_id"]
        scope_id = int(str(scope_value)) if scope_value is not None else None
        served_fixtures = [
            fixture_row for fixture_row in played_fixtures
            if int(str(fixture_row["fixture_id"])) != suspension["offence_fixture_id"]
            and str(fixture_row["scheduled_on"]) >= str(suspension["starts_on"])
            and (scope_id is None
                 or int(str(fixture_row["division_id"])) == scope_id)]
        served = len(served_fixtures)
        banned = int(suspension["matches_banned"])
        counting_upcoming = [
            fixture_row for fixture_row in upcoming_fixtures
            if scope_id is None
            or int(str(fixture_row["division_id"])) == scope_id]
        next_fixture = counting_upcoming[0] if counting_upcoming else None
        remaining = max(0, banned - served)
        total_remaining += remaining
        projected_served_on = (
            scope_day.isoformat() if remaining == 0 else
            str(counting_upcoming[remaining - 1]["scheduled_on"])
            if len(counting_upcoming) >= remaining else None)
        details.append({
            "suspension_id": suspension["suspension_id"],
            "case_id": suspension["case_id"], "offence": suspension["offence"],
            "reason": suspension["reason"],
            "starts_on": suspension["starts_on"],
            "ends_on": suspension["ends_on"],
            "scope": ("division" if scope_id is not None else "all_competitions"),
            "scope_division_id": scope_id,
            "scope_division": suspension["scope_division"],
            "matches_banned": banned, "matches_served": served,
            "stored_matches_served": suspension["matches_served"],
            "remaining": remaining,
            "over_served": served > banned,
            "serving_drift": int(suspension["matches_served"] or 0) != served,
            "scheduled_counting_fixtures": len(counting_upcoming),
            "projected_served_on": projected_served_on,
            "return_date_known": projected_served_on is not None,
            "served_fixtures": served_fixtures,
            "next_counting_fixture": next_fixture})
    return {"player_id": player_id, "player": suspended_player["full_name"], "on": on,
            "banned": bool(details), "active_suspensions": details,
            "total_remaining": total_remaining}


_TARIFF_ALIASES = {"crowd_trouble": "crowd_disorder"}


def case_sanction_preview(repo: Repository, case_id: int, *,
                          plea_stage: str = "after_evidence") -> dict[str, object]:
    """Tariff sanction preview for a case, with repeat escalation.

    Prior decided cases for the same subject (player, else team)
    drive the repeat multiplier; the plea stage then discounts the
    escalated fine and may credit one match.  Offences with no
    published tariff (``other``, ``second-yellow``,
    ``denying-goal-chance``) report ``tariff_available`` false with
    the domain default ban instead of an invented price.  This is a
    preview: ``case decide`` still records the imposed sanction.
    """
    preview_case = repo.get("discipline-case", case_id)
    offence = str(preview_case["offence"])
    subject_clause = ("player_id = ?" if preview_case["player_id"] is not None
                      else "team_id = ?")
    subject_id = preview_case["player_id"] if preview_case["player_id"] is not None \
        else preview_case["team_id"]
    priors = repo.store.query(
        "SELECT id AS case_id, offence, reported_on, points_deducted,"
        " fine_cents FROM discipline_cases WHERE " + subject_clause
        + " AND status = 'decided' AND id != ? ORDER BY reported_on, id",
        (subject_id, case_id)) if subject_id is not None else []
    tariff_code = _TARIFF_ALIASES.get(offence.replace("-", "_"),
                                      offence.replace("-", "_"))
    base: dict[str, object] | None = None
    escalated: dict[str, object] | None = None
    plea: dict[str, object] | None = None
    if tariff_code in discipline_tariff.known_offences():
        tariff = discipline_tariff.tariff_for(tariff_code)
        priced = discipline_tariff.repeat_escalation(tariff_code, len(priors))
        outcome = plea_discount(priced.fine_cents, priced.matches, plea_stage)
        base = {"matches": tariff.matches, "fine_cents": tariff.fine_cents,
                "points": tariff.points}
        escalated = discipline_tariff.priced_sanction_row(priced)
        plea = {"stage": outcome.stage, "discount_bp": outcome.discount_bp,
                "fine_payable_cents": outcome.fine_payable_cents,
                "matches_after_plea": outcome.matches_after_plea}
    return {"case_id": case_id, "offence": offence, "status": preview_case["status"],
            "player_id": preview_case["player_id"], "team_id": preview_case["team_id"],
            "tariff_code": tariff_code if base is not None else None,
            "tariff_available": base is not None,
            "domain_default_ban": BAN_BY_OFFENCE.get(offence, 1),
            "prior_decided_cases": priors, "prior_count": len(priors),
            "base_tariff": base, "escalated": escalated, "plea": plea}
