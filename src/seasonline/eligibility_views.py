"""Live eligibility views: age bands, windows, squads, transfers, audits.

Computed from stored rows at explicit dates; nothing here writes.
The pure engines in ``eligibility_rules``/``eligibility_windows`` own
the arithmetic, these adapters feed them stored values and render
verdicts with the dates an operator needs to act on them.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.eligibility_rules import AgeBand, check_age_band
from seasonline.eligibility_windows import deadline_status, registration_quote
from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.timeutil import age_on, parse_date


def _turns_on(born: date, years: int) -> date:
    """Date a player turns ``years``; 29 Feb birthdays fall on 1 Mar
    in non-leap years, matching ``age_on`` exactly."""
    try:
        return date(born.year + years, born.month, born.day)
    except ValueError:
        return date(born.year + years, 3, 1)


def player_age_band(repo: Repository, player_id: int, *, team_id: int,
                    playing_up_years: int = 0) -> dict[str, object]:
    """Age-band verdict for a player against a team's division.

    Age is judged on the season start date.  Boundary dates are exact:
    turning ``min_age`` on the season start is in band, turning it the
    day after is a year short; turning ``max_age + 1`` on the season
    start is too old, the day after is still in band.  A division with
    only one bound judges that bound alone; with neither, the verdict
    is ``unbanded`` and no age judgement is invented.
    """
    require_input(0 <= playing_up_years <= 3, "invalid_playing_up",
                  f"years {playing_up_years}")
    player = repo.get("player", player_id)
    team, division, season = repo.team_context(team_id)
    born = parse_date(str(player["date_of_birth"]), field="date_of_birth")
    season_start = parse_date(str(season["starts_on"]), field="starts_on")
    age = age_on(born, season_start)
    min_age = division["min_age"]
    max_age = division["max_age"]
    if min_age is not None and max_age is not None:
        verdict = check_age_band(born, AgeBand(int(min_age), int(max_age)),
                                 season_start, playing_up_years)
        category, eligible = verdict.category, verdict.eligible
        shortfall, excess = verdict.shortfall_years, verdict.excess_years
    elif min_age is not None and age < int(min_age):
        shortfall = int(min_age) - age
        category = "playing_up" if shortfall <= playing_up_years else "too_young"
        eligible, excess = category == "playing_up", 0
    elif max_age is not None and age > int(max_age):
        category, eligible, shortfall, excess = "too_old", False, 0, age - int(max_age)
    elif min_age is None and max_age is None:
        category, eligible, shortfall, excess = "unbanded", True, 0, 0
    else:
        category, eligible, shortfall, excess = "in_band", True, 0, 0
    return {
        "player_id": player_id, "player": player["full_name"],
        "date_of_birth": born.isoformat(), "team_id": team_id,
        "team": team["name"], "division_id": division["id"],
        "division": division["name"], "season_id": season["id"],
        "season_starts_on": season_start.isoformat(),
        "age_at_season_start": age, "min_age": min_age, "max_age": max_age,
        "playing_up_years": playing_up_years, "category": category,
        "eligible": eligible, "shortfall_years": shortfall,
        "excess_years": excess,
        "turns_min_age_on": (_turns_on(born, int(min_age)).isoformat()
                             if min_age is not None else None),
        "last_in_band_day": ((_turns_on(born, int(max_age) + 1)
                              - timedelta(days=1)).isoformat()
                             if max_age is not None else None),
        "birthday_on_season_start": _turns_on(born, age) == season_start,
    }


def season_registration_window(repo: Repository, season_id: int, *, on: str,
                               grace_days: int = 0,
                               base_fee_cents: int = 0) -> dict[str, object]:
    """Registration window phase, late fee and live counts at ``on``.

    The window dates come from the season; ``grace_days`` and
    ``base_fee_cents`` are operator policy supplied per call (the
    season stores no fee), priced by the pure window engine: grace
    surcharges step 25/50/100 percent and a closed window quotes no
    fee at all rather than a number nobody may pay.
    """
    day = parse_date(on, field="on")
    season = repo.get("season", season_id)
    opens = parse_date(str(season["registration_opens_on"]))
    closes = parse_date(str(season["registration_closes_on"]))
    quote = registration_quote(opens, closes, grace_days, base_fee_cents, day)
    deadline = deadline_status(closes, day)
    counts = repo.store.query_one(
        "SELECT SUM(status = 'pending') AS pending,"
        " SUM(status = 'approved') AS approved,"
        " SUM(status = 'rejected') AS rejected FROM registrations"
        " WHERE season_id = ?", (season_id,)) or {}
    return {"season_id": season_id, "season": season["name"], "on": on,
            "opens_on": opens.isoformat(), "closes_on": closes.isoformat(),
            "phase": quote.phase, "fee_cents": quote.fee_cents,
            "base_fee_cents": base_fee_cents, "grace_days": grace_days,
            "days_until_open": quote.days_until_open,
            "days_late": quote.days_late,
            "days_until_close": quote.days_until_close,
            "deadline_status": deadline.status,
            "registrations_pending": int(counts.get("pending") or 0),
            "registrations_approved": int(counts.get("approved") or 0),
            "registrations_rejected": int(counts.get("rejected") or 0)}


def division_waitlist_order(repo: Repository, division_id: int, *, as_of: str,
                            division_capacity: int | None = None
                            ) -> dict[str, object]:
    """Waitlist promotion order for a division at ``as_of``.

    Promotion is first-come: waiting entries order by ``joined_on``
    then id, and ``waitlist offer`` refuses to skip the head of that
    queue.  Offered entries are shown separately with their expiry;
    an offer past expiry at ``as_of`` is flagged, not silently
    re-queued -- expiring it is the respond verb's recorded act.
    """
    day = parse_date(as_of, field="as_of")
    division, _season = repo.division_and_season(division_id)
    rows = repo.store.query(
        "SELECT id, team_name, joined_on, status, offered_on,"
        " offer_expires_on FROM waitlist_entries WHERE division_id = ?"
        " AND status IN ('waiting','offered')"
        " ORDER BY joined_on, id", (division_id,))
    waiting: list[dict[str, object]] = []
    offered: list[dict[str, object]] = []
    for row in rows:
        joined = parse_date(str(row["joined_on"]))
        entry = {"entry_id": row["id"], "team_name": row["team_name"],
                 "joined_on": row["joined_on"],
                 "days_waiting": (day - joined).days}
        if row["status"] == "waiting":
            waiting.append({"position": len(waiting) + 1, **entry})
        else:
            expires = row["offer_expires_on"]
            offered.append({**entry, "offered_on": row["offered_on"],
                            "offer_expires_on": expires,
                            "offer_expired_at_as_of": bool(
                                expires and str(expires) < as_of)})
    active_teams = repo.store.scalar_int(
        "SELECT COUNT(*) FROM teams WHERE division_id = ?"
        " AND status = 'active'", (division_id,))
    return {"division_id": division_id, "division": division["name"],
            "as_of": as_of, "active_teams": active_teams,
            "division_capacity": division_capacity,
            "places_free": (None if division_capacity is None
                            else max(0, division_capacity - active_teams)),
            "next_to_offer": waiting[0]["entry_id"] if waiting else None,
            "waiting": waiting, "offered": offered}
