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

__all__ = ("YouthtravelBoard", "YouthtravelLine", "YouthtravelTeam", "youthtravel_board")


class YouthtravelTeam(NamedTuple):
    """One youth team's declared away trips in kilometres."""

    youthtravel_team: str
    youthtravel_band: str
    youthtravel_trips_km: tuple[int, ...]


class YouthtravelLine(NamedTuple):
    """One team's travel verdict against its band caps."""

    youthtravel_line_team: str
    youthtravel_line_band: str
    youthtravel_line_trips: int
    youthtravel_line_total_km: int
    youthtravel_line_longest_km: int
    youthtravel_line_average_km_bp: int
    youthtravel_line_verdict: str


class YouthtravelBoard(NamedTuple):
    """All teams with the count over a cap."""

    youthtravel_lines: tuple[YouthtravelLine, ...]
    youthtravel_over_cap: int


def youthtravel_board(teams: Sequence[YouthtravelTeam], *,
                 caps_km: dict[str, tuple[int, int]]) -> YouthtravelBoard:
    """Longest-trip and season-total caps per declared band."""
    refuse_empty(teams, "youthtravel_no_teams", "no youth teams supplied")
    refuse_empty(caps_km, "youthtravel_no_caps", "no band travel caps declared")
    lines: list[YouthtravelLine] = []
    over = 0
    for team in teams:
        _travel_bad(team.youthtravel_band not in caps_km, "youthtravel_unknown_band",
                    f"team {team.youthtravel_team!r} band {team.youthtravel_band!r} "
                    "has no declared travel cap")
        refuse_negative("youthtravel_trip_negative", f"team {team.youthtravel_team!r}",
                        *team.youthtravel_trips_km)
        longest_cap, total_cap = caps_km[team.youthtravel_band]
        total = sum(team.youthtravel_trips_km)
        longest = max(team.youthtravel_trips_km, default=0)
        verdict = ("longest_trip_over_cap" if longest > longest_cap
                   else "season_total_over_cap" if total > total_cap
                   else "within_caps")
        over += verdict != "within_caps"
        lines.append(YouthtravelLine(
            team.youthtravel_team, team.youthtravel_band, len(team.youthtravel_trips_km),
            total, longest,
            basis_points_of(total, len(team.youthtravel_trips_km) * 100)
            if team.youthtravel_trips_km else 0,
            verdict))
    lines.sort(key=lambda line: -line.youthtravel_line_total_km)
    return YouthtravelBoard(tuple(lines), over)
