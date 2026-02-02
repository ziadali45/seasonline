"""Division age census: approved players by age band at a date.

Split from ``eligibility_reporting``: the expiry horizon stays
there, while the census assessor and its repository adapter live
here.  Ages are judged at an explicit date from player birth
dates; ``eligibility_reporting`` re-exports these names lazily
for its existing callers.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _census_dataclass

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import REGISTRATION_PLAYER_NAME_JOIN, REGISTRATION_TEAM_JOIN
from seasonline.timeutil import age_on, as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict

AGE_BANDS = ("under_16", "age_16_17", "age_18_20", "age_21_24", "age_25_plus")


@_census_dataclass(slots=True, frozen=True, eq=True)
class AgeBandLine:
    """One age band of the division census."""

    age_band: str  # under_16, age_16_17 and friends
    player_count: int  # approved players in this band
    share_basis_points: int  # share of the census, floored


@_census_dataclass(frozen=True, slots=True, eq=True)
class DivisionCensus(BlockerVerdict):
    """Age census of a division's approved players at a date."""

    census_lines: tuple[AgeBandLine, ...]
    player_total: int  # approved players counted
    youngest_age: int | None  # youngest approved player's age
    oldest_age: int | None  # oldest approved player's age
    outside_band_count: int  # players outside the division age band


def _age_band_name(age: int) -> str:
    if age < 16:
        return "under_16"
    if age <= 17:
        return "age_16_17"
    if age <= 20:
        return "age_18_20"
    if age <= 24:
        return "age_21_24"
    return "age_25_plus"


def assess_division_census(*, ages: Iterable[int],
                           min_age: int | None = None,
                           max_age: int | None = None) -> DivisionCensus:
    """Census approved player ages into bands at the reading date.

    Ages outside the division's declared ``min_age``/``max_age``
    band are counted and block the census -- they are registered
    players the division rules say should not be there, however
    they arrived.  Shares are floored basis points of the total.
    """
    require_input(min_age is None or min_age >= 0, "census_min_age",
                  "census minimum age must not be negative")
    require_input(max_age is None or max_age >= 0, "census_max_age",
                  "census maximum age must not be negative")
    require_input(min_age is None or max_age is None or min_age <= max_age,
                  "census_age_band", "census age band is inverted")
    age_rows = list(ages)
    band_counts = {band: 0 for band in AGE_BANDS}
    for age in age_rows:  # validate and band every approved age
        require_input(age >= 0, "census_age", "player age must not be negative")
        band_counts[_age_band_name(age)] += 1
    outside = sum(1 for age in age_rows
                  if (min_age is not None and age < min_age)
                  or (max_age is not None and age > max_age))
    census_lines = tuple(AgeBandLine(
        age_band=band, player_count=band_counts[band],
        share_basis_points=basis_points_of(band_counts[band], len(age_rows)))
        for band in AGE_BANDS)
    return DivisionCensus(
        census_lines=census_lines, player_total=len(age_rows),
        youngest_age=min(age_rows) if age_rows else None,
        oldest_age=max(age_rows) if age_rows else None,
        outside_band_count=outside,
        blockers=(("census_outside_age_band",) if outside else ()))


def division_census(repo: Repository, division_id: int, *,
                    as_of: str) -> dict[str, object]:  # census board
    """Age census for one division's approved players at ``as_of``.

    Ages are completed years on ``as_of`` from stored birth dates;
    the division's declared age band judges who sits outside it.
    """
    census_division = repo.get("division", division_id)
    census_day = as_of_date(as_of)
    player_rows = repo.store.query(
        "SELECT p.date_of_birth FROM registrations r" + REGISTRATION_PLAYER_NAME_JOIN +
        REGISTRATION_TEAM_JOIN +
        " WHERE t.division_id = ? AND r.status = 'approved'"
        " ORDER BY p.date_of_birth, p.id", (division_id,))
    census_ages = [age_on(parse_date(str(row["date_of_birth"]),
                                     field="date_of_birth"), census_day)
                   for row in player_rows]
    census_assessment = assess_division_census(
        ages=census_ages,
        min_age=(int(census_division["min_age"])
                 if census_division["min_age"] is not None else None),
        max_age=(int(census_division["max_age"])
                 if census_division["max_age"] is not None else None))
    census_board: dict[str, object] = {
        "division_id": division_id, "division": census_division["name"],
        "as_of": census_day.isoformat(),
        "player_total": census_assessment.player_total,
        "youngest_age": census_assessment.youngest_age,
        "oldest_age": census_assessment.oldest_age,
        "outside_band_count": census_assessment.outside_band_count,
        "blockers": list(census_assessment.blockers),  # outside-band blocker
        "bands": [{
            "band": line.age_band, "player_count": line.player_count,
            "share_basis_points": line.share_basis_points}
            for line in census_assessment.census_lines],
    }
    return census_board
