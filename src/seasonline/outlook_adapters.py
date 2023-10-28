"""Live standings outlook adapters over stored results."""

from __future__ import annotations

from seasonline.domain_standings import (
    counted_results,
    division_season,
    scoring_of,
    standings,
    table_cell,
)
from seasonline.repository import Repository
from seasonline.standings_outlook import form_window_points
from seasonline.standings_projection import ProjectionScoring
from seasonline.timeutil import parse_date


def division_form_report(repo: Repository, division_id: int, *,
                         as_of: str, window: int = 5
                         ) -> dict[str, object]:
    """Recent-form table for a division at ``as_of``.

    Positions and points come from the live standings (deductions and
    tiebreaks included); form letters are rebuilt from live results
    in played order -- disputed results count until voided, matching
    the standings definition -- so a window wider than the standings
    row's five-letter form string stays exact.  Form points use the
    season scoring; a season whose scoring does not reward winning
    over drawing refuses in the outlook engine.  Points per match is
    an exact fraction string, never a rounded float.
    """
    parse_date(as_of, field="as_of")
    division, season = division_season(repo, division_id)
    season_scoring = scoring_of(season)
    scoring = ProjectionScoring(win=season_scoring.win, draw=season_scoring.draw,
                                loss=season_scoring.loss)
    letters: dict[int, list[str]] = {}
    for row in counted_results(repo, division_id, as_of=as_of):
        home, away = int(row["home_team_id"]), int(row["away_team_id"])
        home_score, away_score = int(row["home_score"]), int(
            row["away_score"])
        if home_score > away_score:
            pair = ("W", "L")
        elif home_score < away_score:
            pair = ("L", "W")
        else:
            pair = ("D", "D")
        letters.setdefault(home, []).append(pair[0])
        letters.setdefault(away, []).append(pair[1])
    teams: list[dict[str, object]] = []
    for row in standings(repo, division_id, as_of=as_of):
        team_id = table_cell(row, "team_id")
        recent = letters.get(team_id, [])
        form = form_window_points(recent, window, scoring)
        teams.append({
            "position": row["position"], "team_id": team_id,
            "team": row["team"], "points": row["points"],
            "played": row["played"],
            "form": "".join(recent[-window:]) if window >= 1 else "",
            "form_played": form.played, "form_wins": form.wins,
            "form_draws": form.draws, "form_losses": form.losses,
            "form_points": form.points,
            "points_per_match": str(form.points_per_match)})
    return {"division_id": division_id, "division": division["name"],
            "as_of": as_of, "window": window, "teams": teams}
