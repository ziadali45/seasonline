"""Live eligibility views: age bands, windows, squads, transfers, audits.

Computed from stored rows at explicit dates; nothing here writes.
The pure engines in ``eligibility_rules``/``eligibility_windows`` own
the arithmetic, these adapters feed them stored values and render
verdicts with the dates an operator needs to act on them.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.eligibility_rules import AgeBand, check_age_band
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
