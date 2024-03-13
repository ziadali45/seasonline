"""Live planning adapters beyond the CLI verbs.

``engine_adapters`` backs the four planning verbs; this module binds
the remaining pure engines to stored rows for library callers.  The
rule throughout: facts the store does not hold are parameters, never
invented defaults -- travel distance to a venue is supplied per
official, and an official with no supplied distance is refused by
name rather than scored as living next door.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time, timedelta

from seasonline.fees_allocation import arrears_ageing
from seasonline.matchday_planning import ExpiryItem, expiry_forecast
from seasonline.officials_planning import (
    FixtureNeed,
    OfficialCandidate,
    crew_completeness,
    recommend_appointments,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    ASSIGNMENT_FIXTURE_JOIN,
    ClauseBuilder,
    assignment_fixture_join,
)
from seasonline.timeutil import as_of_date, parse_date, parse_time

_ENGINE_ROLE = {"referee": "referee", "assistant": "assistant",
                "assistant-1": "assistant", "assistant-2": "assistant",
                "fourth-official": "fourth_official",
                "fourth_official": "fourth_official"}


def _kickoff_moment(fixture: dict[str, object]) -> datetime:
    return datetime.combine(
        parse_date(str(fixture["scheduled_on"]), field="scheduled_on"),
        parse_time(str(fixture["kickoff_at"])))


def official_recommendations(
        repo: Repository, fixture_id: int, *,
        travel_km: Mapping[int, int], role: str = "referee",
        limit: int | None = None) -> dict[str, object]:
    """Rank stored officials for one fixture role, explaining exclusions.

    Eligibility mirrors ``assignment_conflicts`` (active, unaffiliated,
    qualified for the tier) plus the planning engine's availability and
    rest rules: an overlapping offered/confirmed/completed assignment
    removes the day from availability, and the last completed or
    confirmed assignment before kickoff sets the rest clock.  Officials
    already assigned to this fixture, missing a supplied travel
    distance, or beyond their own ``max_travel_km`` are refused with
    adapter reason codes before scoring.  Division tiers above six
    have no published crew shape and refuse in the engine.
    """
    fixture, official_division = repo.fixture_and_division(fixture_id)
    kickoff = _kickoff_moment(fixture)
    duration = int(official_division["match_minutes"])
    window_end = kickoff + timedelta(
        minutes=duration + int(official_division["turnaround_minutes"]))
    assignments = repo.store.query(
        "SELECT a.recommended_official_id, a.fixture_id, a.assignment_role, a.status,"
        " f.scheduled_on, f.kickoff_at, d.match_minutes,"
        " d.turnaround_minutes"
        + assignment_fixture_join(
            "a.status IN ('offered', 'confirmed', 'completed')") +
        " ORDER BY a.recommended_official_id, f.scheduled_on, f.kickoff_at, a.id")
    familiar: dict[int, set[int]] = {}
    last_end: dict[int, datetime] = {}
    busy: set[int] = set()
    already: set[int] = set()
    crew_roles: list[str] = []
    assessors = 0
    for row in assignments:
        recommended_official_id = int(row["official_id"])
        start = datetime.combine(
            parse_date(str(row["scheduled_on"]), field="scheduled_on"),
            parse_time(str(row["kickoff_at"])))
        end = start + timedelta(minutes=int(row["match_minutes"])
                                + int(row["turnaround_minutes"]))
        if int(row["fixture_id"]) == fixture_id:
            already.add(recommended_official_id)
            mapped = _ENGINE_ROLE.get(str(row["assignment_role"]))
            if mapped is None:
                assessors += 1
            if mapped is not None:
                crew_roles.append(mapped)
        if int(row["fixture_id"]) != fixture_id:
            if start < window_end and kickoff < end:
                busy.add(recommended_official_id)
            if (row["status"] in ("confirmed", "completed")
                    and end <= kickoff
                    and end > last_end.get(recommended_official_id, datetime.min)):
                last_end[recommended_official_id] = end
    for row in repo.store.query("SELECT a.recommended_official_id, f.home_team_id, f.away_team_id"
            " FROM official_assignments a"
            + ASSIGNMENT_FIXTURE_JOIN +
            " WHERE a.status = 'completed'"):
        familiar.setdefault(int(row["official_id"]), set()).update(
            (int(row["home_team_id"]), int(row["away_team_id"])))
    officials = repo.store.query("SELECT * FROM officials ORDER BY id")
    names = {int(row["id"]): str(row["full_name"]) for row in officials}
    candidates: list[OfficialCandidate] = []
    refused: list[tuple[int, str]] = []
    day_start = datetime.combine(kickoff.date(), time.min)
    for official in officials:
        recommended_official_id = int(official["id"])
        distance = travel_km.get(recommended_official_id)
        cap = official["max_travel_km"]
        refusal = ("already_assigned" if recommended_official_id in already else
                   "travel_unknown" if distance is None else
                   "travel_over_max"
                   if cap is not None and distance > int(cap) else None)
        if refusal is not None:
            refused.append((recommended_official_id, refusal))
        if refusal is None and distance is not None:
            affiliated = official["affiliated_team_id"]
            candidates.append(OfficialCandidate(
                recommended_official_id=recommended_official_id,
                level=int(official["qualification_level"]),
                travel_km=distance,
                affiliated_team_id=(None if affiliated is None
                                    else int(affiliated)),
                familiar_team_ids=frozenset(familiar.get(recommended_official_id, ())),
                availability=() if recommended_official_id in busy else (
                    (day_start, day_start + timedelta(days=1)),),
                last_assignment_end=last_end.get(recommended_official_id),
                status=str(official["status"])))
    need = FixtureNeed(division_tier=int(official_division["tier"]),
                       home_team_id=int(fixture["home_team_id"]),
                       away_team_id=int(fixture["away_team_id"]),
                       kickoff=kickoff,
                       role=_ENGINE_ROLE.get(role, role),
                       duration_minutes=duration)
    recommendation = recommend_appointments(tuple(candidates), need,
                                            limit=limit)
    refused.extend(recommendation.refused)
    crew = crew_completeness(int(official_division["tier"]), tuple(crew_roles))
    return {"fixture_id": fixture_id, "role": role,
        "division_tier": int(official_division["tier"]),
        "ranked": [{"official_id": score.recommended_official_id,
                    "official": names[score.recommended_official_id],
                    "total": score.total,
                    "level_points": score.level_points,
                    "travel_points": score.travel_points,
                    "rest_points": score.rest_points,
                    "familiarity_points": score.familiarity_points}
                   for score in recommendation.ranked],
        "refused": [{"official_id": recommended_official_id,
                     "official": names[recommended_official_id], "reason": reason}
                    for recommended_official_id, reason in sorted(refused)],
        "crew": {"required": [list(pair) for pair in crew.required],
                 "missing": [list(pair) for pair in crew.missing],
                 "surplus": [list(pair) for pair in crew.surplus],
                 "complete": crew.complete,
                 "completeness_basis_points":
                     crew.completeness_basis_points,
                 "assessors_assigned": assessors},
    }


_AGEING_LABELS = ("current", "days_1_30", "days_31_60", "days_61_90",
                  "over_90")


def arrears_ageing_report(repo: Repository, *, as_of: str,
                          team_id: int | None = None,
                          season_id: int | None = None) -> dict[str, object]:
    """Age every open invoice balance into the published buckets.

    Open means issued, part-paid or overdue with a positive balance;
    draft, paid, void and written-off invoices never enter arrears,
    and a negative stored balance refuses in the engine instead of
    netting against other teams.  Team/season filters are checked for
    existence so a typo is a refusal, not an empty report.
    """
    ageing_assessed_on = as_of_date(as_of)
    ageing_filter = ClauseBuilder(
        "status IN ('issued', 'part-paid', 'overdue')", "balance_cents > 0")
    repo.require_optional("team", team_id)
    ageing_filter.add_if(team_id is not None, "team_id = ?", team_id)
    if season_id is not None:
        _arrears_season = repo.get("season", season_id)
    ageing_filter.add_if(season_id is not None, "season_id = ?", season_id)
    arrears_rows = repo.store.query(
        "SELECT id, due_on, balance_cents FROM invoices"
        + ageing_filter.where_sql + " ORDER BY due_on, id", ageing_filter.bound)
    ageing = arrears_ageing(
        [(str(row["id"]), parse_date(str(row["due_on"]), field="due_on"),
          int(row["balance_cents"])) for row in arrears_rows], as_of=ageing_assessed_on)
    amounts = (ageing.current_cents, ageing.days_1_30_cents,
               ageing.days_31_60_cents, ageing.days_61_90_cents,
               ageing.over_90_cents)
    return {"as_of": as_of, "team_id": team_id, "season_id": season_id,
            "invoice_count": len(arrears_rows),
            "oldest_due_on": arrears_rows[0]["due_on"] if arrears_rows else None,
            "total_cents": ageing.total_cents,
            "buckets": [{"label": label, "cents": cents, "count": count}
                        for label, cents, count in zip(
                            _AGEING_LABELS, amounts, ageing.bucket_counts,
                            strict=True)]}


def expiry_report(repo: Repository, *, as_of: str,
                  horizons: tuple[int, ...] = (7, 30, 90)) -> dict[str, object]:
    """Forecast document and medical-clearance expiries by horizon band.

    Only live records enter: documents valid/expiring with an expiry
    date, clearances still valid.  Superseded, revoked and already
    status-expired rows are excluded, while a live row whose date has
    passed lands in the expired band where the drift is visible.  The
    engine buckets bare ids, so each kind is forecast separately and
    merged by band -- a document and a clearance sharing an id stay
    distinct items.
    """
    expiry_assessed_on = as_of_date(as_of)
    sources = (
        ("document", "SELECT id, expires_on FROM documents"
                     " WHERE status IN ('valid', 'expiring')"
                     " AND expires_on IS NOT NULL ORDER BY expires_on, id"),
        ("clearance", "SELECT id, expires_on FROM medical_clearances"
                      " WHERE status = 'valid'"
                      " ORDER BY expires_on, id"))
    details: dict[tuple[str, int], str] = {}
    merged: dict[str, tuple[int | None, list[dict[str, object]]]] = {}
    expiry_sequence: list[str] = []
    for kind, sql in sources:
        expiry_items: list[ExpiryItem] = []
        for row in repo.store.query(sql):
            details[(kind, int(row["id"]))] = str(row["expires_on"])
            expiry_items.append(ExpiryItem(int(row["id"]), kind, parse_date(
                str(row["expires_on"]), field="expires_on")))
        for bucket in expiry_forecast(tuple(expiry_items), expiry_assessed_on,
                                      horizons):
            entry = merged.get(bucket.label)
            if entry is None:
                entry = (bucket.horizon_days, [])
                merged[bucket.label] = entry
                expiry_sequence.append(bucket.label)
            for subject_id in bucket.subject_ids:
                expires_on = details[(kind, subject_id)]
                entry[1].append({
                    "kind": kind, "id": subject_id,
                    "expires_on": expires_on,
                    "days_until": (parse_date(expires_on,
                                              field="expires_on")
                                   - expiry_assessed_on).days})
    buckets: list[dict[str, object]] = []
    for label in expiry_sequence:
        horizon_days, bucket_items = merged[label]
        bucket_items.sort(key=lambda item: (str(item["expires_on"]),
                                            str(item["kind"]),
                                            str(item["id"]).zfill(12)))
        buckets.append({"label": label, "horizon_days": horizon_days,
                        "items": bucket_items,
                        "count": len(bucket_items)})
    return {"as_of": as_of, "horizons": list(horizons),
            "total": len(details), "buckets": buckets}
