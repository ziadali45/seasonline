"""Computed eligibility reporting views: expiry horizon and census.

Readings are taken at an explicit ``as_of`` date from registrations,
medical clearances and player birth dates; no reporting row is
stored.  Pure assessors judge plain expiry facts first, then the
repository adapters gather the stored facts they need.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _eligibility_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    REGISTRATION_PLAYER_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import age_on, as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


class ExpiryFacts(NamedTuple):
    """One dated eligibility expiry: registration or clearance."""

    expiry_player_id: int  # player whose eligibility expires
    expiry_player_name: str  # display name carried into the board
    expiry_kind: str  # registration or clearance
    expires_on: date  # last day the eligibility covers


@_eligibility_dataclass(slots=True, frozen=True)
class ExpiryLine:
    """One expiry judged at the reading date."""

    expiry_player_id: int  # player this line judges
    expiry_player_name: str  # player display name
    expiry_kind: str  # kind carried into the expiry line
    expires_on: date  # expiry date carried through
    days_remaining: int  # signed days from as_of to expiry
    expiry_state: str  # expired, expiring or current


@_eligibility_dataclass(frozen=True, slots=True)
class ExpiryHorizon(BlockerVerdict):
    """Eligibility expiries: expired, expiring soon and current."""

    expiry_lines: tuple[ExpiryLine, ...]
    expired_count: int  # expiries already past at as_of
    expiring_count: int  # expiries inside the warning window
    current_count: int  # expiries beyond the warning window
    next_expiry_on: date | None  # earliest expiry still in future


def assess_expiry_horizon(*, as_of: date, expiries: Iterable[ExpiryFacts],
                          warn_days: int = 30) -> ExpiryHorizon:
    """Judge eligibility expiries at ``as_of`` with a warning window.

    An expiry covers its expiry day itself, so it reads ``expired``
    only the day after; inside ``warn_days`` it reads ``expiring``
    and a secretary can renew it before it lapses.  Expired
    eligibility is a blocker naming the player and kind.
    """
    require_input(warn_days >= 0, "expiry_warn_days",
                  "expiry warn days must not be negative")
    expiry_lines: list[ExpiryLine] = []
    expiry_blockers: list[str] = []
    for facts in sorted(expiries, key=lambda row: (row.expires_on,
                                                   row.expiry_player_id,
                                                   row.expiry_kind)):
        require_input(facts.expiry_kind in ("registration", "clearance"),
                      "expiry_kind",
                      f"unknown expiry kind {facts.expiry_kind!r}")
        expiry_state = "current"
        days_remaining = (facts.expires_on - as_of).days
        if days_remaining < 0:
            expiry_state = "expired"
            expiry_blockers.append(
                f"eligibility_expired:{facts.expiry_kind}:"
                f"{facts.expiry_player_id}")
        elif days_remaining <= warn_days:
            expiry_state = "expiring"
        if days_remaining > warn_days:
            expiry_state = "current"  # beyond warning window
        expiry_lines.append(ExpiryLine(
            expiry_player_id=facts.expiry_player_id,
            expiry_player_name=facts.expiry_player_name,
            expiry_kind=facts.expiry_kind, expires_on=facts.expires_on,
            days_remaining=days_remaining, expiry_state=expiry_state))
    future_expiries = [line.expires_on for line in expiry_lines
                       if line.days_remaining >= 0]
    return ExpiryHorizon(
        expiry_lines=tuple(expiry_lines),
        expired_count=sum(1 for line in expiry_lines
                          if line.expiry_state == "expired"),
        expiring_count=sum(1 for line in expiry_lines
                           if line.expiry_state == "expiring"),
        current_count=sum(1 for line in expiry_lines
                          if line.expiry_state == "current"),
        next_expiry_on=min(future_expiries) if future_expiries else None,
        blockers=tuple(expiry_blockers))


def season_expiry_horizon(repo: Repository, season_id: int, *, as_of: str,
                          warn_days: int = 30) -> dict[str, object]:
    """Expiry horizon for one season's approved players at ``as_of``.

    Registration expiries come from ``eligible_until`` where set;
    clearance expiries from each approved player's latest valid
    medical clearance, so a renewed clearance supersedes the old.
    """
    expiry_season = repo.get("season", season_id)
    expiry_day = as_of_date(as_of)
    registration_rows = repo.store.query(
        "SELECT r.player_id, p.full_name, r.eligible_until AS expires_on"
        + REGISTRATION_PLAYER_JOIN + APPROVED_SEASON_REGISTRATIONS
        + " AND r.eligible_until IS NOT NULL ORDER BY r.eligible_until, r.id",
        (season_id,))  # approved registration expiries
    clearance_rows = repo.store.query(
        "SELECT r.player_id, p.full_name, MAX(m.expires_on) AS expires_on"
        + REGISTRATION_PLAYER_JOIN
        + " JOIN medical_clearances m ON m.player_id = r.player_id"
        " AND m.status = 'valid'" + APPROVED_SEASON_REGISTRATIONS
        + " GROUP BY r.player_id, p.full_name"
        " ORDER BY expires_on, r.player_id",
        (season_id,))  # latest valid clearance per player

    def expiry_facts(rows: list[Row],
                     kind: str) -> list[ExpiryFacts]:
        return [ExpiryFacts(
            expiry_player_id=int(row["player_id"]),
            expiry_player_name=str(row["full_name"]), expiry_kind=kind,
            expires_on=parse_date(str(row["expires_on"]), field="expires_on"))
            for row in rows]  # expiry facts for one kind

    horizon = assess_expiry_horizon(
        as_of=expiry_day, warn_days=warn_days,
        expiries=[*expiry_facts(registration_rows, "registration"),
                  *expiry_facts(clearance_rows, "clearance")])
    horizon_board: dict[str, object] = {  # expiry horizon board
        "season_id": season_id, "season": expiry_season["name"],
        "as_of": expiry_day.isoformat(), "warn_days": warn_days,
        "expired_count": horizon.expired_count,
        "expiring_count": horizon.expiring_count,
        "current_count": horizon.current_count,
        "next_expiry_on": (horizon.next_expiry_on.isoformat()
                           if horizon.next_expiry_on else None),
        "blockers": list(horizon.blockers),  # expired eligibility blockers
        "expiries": [{
            "player_id": line.expiry_player_id,
            "player": line.expiry_player_name, "kind": line.expiry_kind,
            "expires_on": line.expires_on.isoformat(),
            "days_remaining": line.days_remaining,
            "state": line.expiry_state} for line in horizon.expiry_lines],
    }
    return horizon_board  # expiry horizon reading


AGE_BANDS = ("under_16", "age_16_17", "age_18_20", "age_21_24", "age_25_plus")


@_eligibility_dataclass(slots=True, frozen=True, eq=True)
class AgeBandLine:
    """One age band of the division census."""

    age_band: str  # under_16, age_16_17 and friends
    player_count: int  # approved players in this band
    share_basis_points: int  # share of the census, floored


@_eligibility_dataclass(frozen=True, slots=True, eq=True)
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
        "SELECT p.date_of_birth FROM registrations r"
        " JOIN players p ON p.id = r.player_id"
        " JOIN teams t ON t.id = r.team_id"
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
