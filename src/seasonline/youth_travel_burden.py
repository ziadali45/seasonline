"""Youth travel burden against age-declared distance caps.

Youngest bands travel least: caps are declared per band in
kilometres and judged on the longest single trip and the
season total together, because ten medium trips burden a
family as surely as one long one.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _travel_bad
from seasonline.money import basis_points_of

__all__ = ("TravelBoard", "TravelLine", "TravelTeam", "travel_board")


class TravelTeam(NamedTuple):
    """One youth team's declared away trips in kilometres."""

    travel_team: str
    travel_band: str
    travel_trips_km: tuple[int, ...]


class TravelLine(NamedTuple):
    """One team's travel verdict against its band caps."""

    travel_line_team: str
    travel_line_band: str
    travel_line_trips: int
    travel_line_total_km: int
    travel_line_longest_km: int
    travel_line_average_km_bp: int
    travel_line_verdict: str


class TravelBoard(NamedTuple):
    """All teams with the count over a cap."""

    travel_lines: tuple[TravelLine, ...]
    travel_over_cap: int


def travel_board(teams: Sequence[TravelTeam], *,
                 caps_km: dict[str, tuple[int, int]]) -> TravelBoard:
    """Longest-trip and season-total caps per declared band."""
    refuse_empty(teams, "travel_no_teams", "no youth teams supplied")
    refuse_empty(caps_km, "travel_no_caps", "no band travel caps declared")
    lines: list[TravelLine] = []
    over = 0
    for team in teams:
        _travel_bad(team.travel_band not in caps_km, "travel_unknown_band",
                    f"team {team.travel_team!r} band {team.travel_band!r} "
                    "has no declared travel cap")
        refuse_negative("travel_trip_negative", f"team {team.travel_team!r}",
                        *team.travel_trips_km)
        longest_cap, total_cap = caps_km[team.travel_band]
        total = sum(team.travel_trips_km)
        longest = max(team.travel_trips_km, default=0)
        verdict = ("longest_trip_over_cap" if longest > longest_cap
                   else "season_total_over_cap" if total > total_cap
                   else "within_caps")
        over += verdict != "within_caps"
        lines.append(TravelLine(
            team.travel_team, team.travel_band, len(team.travel_trips_km),
            total, longest,
            basis_points_of(total, len(team.travel_trips_km) * 100)
            if team.travel_trips_km else 0,
            verdict))
    lines.sort(key=lambda line: -line.travel_line_total_km)
    return TravelBoard(tuple(lines), over)
