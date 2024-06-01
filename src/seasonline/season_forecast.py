"""Division completion forecast: finish projection and slack.

Split from ``season_reporting``: season pace stays there, while
the per-division forecast assessor and its repository adapter
live here.  Projections are judged at an explicit date from
fixture counts; ``season_reporting`` re-exports these names
lazily for its existing callers.
"""

from __future__ import annotations

from dataclasses import dataclass as _forecast_dataclass
from datetime import date, timedelta

from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


@_forecast_dataclass(slots=True, frozen=True, eq=True)
class DivisionForecast(BlockerVerdict):
    """Whether a division's remaining rounds fit before season end."""

    remaining_fixtures: int  # fixtures still to play in the division
    remaining_rounds: int  # distinct rounds still to play
    projected_finish_on: date | None  # earliest honest finish date
    slack_days: int | None  # season end minus projected finish
    state: str  # complete, fits, tight or overruns


def assess_division_forecast(*, as_of: date, season_ends_on: date,
                             remaining_fixtures: int, remaining_rounds: int,
                             last_scheduled_on: date | None,
                             round_gap_days: int = 7,
                             tight_slack_days: int = 7) -> DivisionForecast:
    """Project a division finish from its remaining rounds.

    Rounds already scheduled finish on their last scheduled date;
    rounds beyond the calendar are spaced ``round_gap_days`` apart
    from the later of ``as_of`` and that last date, so the projection
    never assumes a round can be played in the past.  Slack inside
    ``tight_slack_days`` reads ``tight`` -- one postponement wave
    would push the division past the season end.
    """
    require_input(remaining_fixtures >= 0, "forecast_fixtures",
                  "remaining fixtures must not be negative")
    require_input(remaining_rounds >= 0, "forecast_rounds",
                  "remaining rounds must not be negative")
    require_input(round_gap_days >= 1, "forecast_gap",
                  "round gap must be at least one day")
    require_input(tight_slack_days >= 0, "forecast_tight_slack",
                  "tight slack must not be negative")
    require_input(remaining_rounds <= remaining_fixtures
                  or remaining_fixtures == 0, "forecast_round_fixtures",
                  "remaining rounds cannot exceed remaining fixtures")
    if remaining_fixtures == 0:
        return DivisionForecast(0, 0, None, None, "complete")
    anchor = max(as_of, last_scheduled_on or as_of)
    unscheduled_rounds = remaining_rounds - (1 if last_scheduled_on else 0)
    projected = anchor + timedelta(days=max(unscheduled_rounds, 0)
                                   * round_gap_days)
    if last_scheduled_on is not None and remaining_rounds <= 1:
        projected = last_scheduled_on
    slack = (season_ends_on - projected).days
    forecast_state = "fits"
    if slack < 0:
        forecast_state = "overruns"
    elif slack <= tight_slack_days:
        forecast_state = "tight"
    forecast_blockers = (("division_overruns_season",)
                         if forecast_state == "overruns" else ())
    return DivisionForecast(remaining_fixtures, remaining_rounds, projected,
                            slack, forecast_state, blockers=forecast_blockers)


def division_forecast(repo: Repository, division_id: int, *, as_of: str,
                      round_gap_days: int = 7) -> dict[str, object]:  # forecast board
    """Completion forecast for one division at ``as_of``.

    Remaining fixtures are scheduled, confirmed or postponed rows;
    their distinct round numbers are the rounds still to fit in, and
    the latest scheduled date anchors rounds already on the calendar.
    """
    division_row = repo.get("division", division_id)
    season_row = repo.get("season", int(division_row["season_id"]))
    forecast_day = as_of_date(as_of)
    remaining_row = repo.store.query_one(
        "SELECT COUNT(*) AS fixtures, COUNT(DISTINCT round_number) AS rounds,"
        " MAX(scheduled_on) AS last_scheduled_on FROM fixtures"
        " WHERE division_id = ? AND status IN ('scheduled','confirmed','postponed')",
        (division_id,)) or {}
    last_scheduled = remaining_row.get("last_scheduled_on")
    forecast = assess_division_forecast(
        as_of=forecast_day,
        season_ends_on=parse_date(str(season_row["ends_on"]), field="ends_on"),
        remaining_fixtures=int(remaining_row.get("fixtures") or 0),
        remaining_rounds=int(remaining_row.get("rounds") or 0),
        last_scheduled_on=(parse_date(str(last_scheduled),
                                      field="scheduled_on")  # anchor round date
                           if last_scheduled else None),
        round_gap_days=round_gap_days)  # operator spacing
    forecast_board: dict[str, object] = {
        "division_id": division_id, "division": division_row["name"],
        "season_id": int(division_row["season_id"]),
        "as_of": forecast_day.isoformat(),
        "season_ends_on": season_row["ends_on"],
        "remaining_fixtures": forecast.remaining_fixtures,
        "remaining_rounds": forecast.remaining_rounds,
        "last_scheduled_on": last_scheduled,
        "projected_finish_on": (forecast.projected_finish_on.isoformat()
                                if forecast.projected_finish_on else None),
        "slack_days": forecast.slack_days, "state": forecast.state,
        "blockers": list(forecast.blockers),
    }
    return forecast_board
