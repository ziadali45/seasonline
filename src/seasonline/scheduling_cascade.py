"""Postponement knock-ons and cascade rebooking.

A postponed fixture touches more than its two teams: neighbours
inside the rest window, whoever holds the same pitch that day, and
every appointed official.  This module judges that blast radius
purely, ranks rebooking slots deterministically, and applies the
best feasible slot through the ordinary reschedule conflict rules.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _scheduling_dc
from datetime import timedelta
from typing import NamedTuple

from seasonline.domain_scheduling import reschedule_fixture
from seasonline.errors import RefusalError, require_input, require_positive
from seasonline.repository import Repository, atomic, json_ids
from seasonline.sql_shapes import json_in
from seasonline.store import Row
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict


class KnockOnFixture(NamedTuple):
    """A fixture near a postponed one, as stored."""

    fixture_id: int  # fixture in the cascade calendar
    division_id: int  # knock on fixture division id
    home_team_id: int
    away_team_id: int
    venue_id: int | None
    pitch: int | None
    scheduled_on: str  # knock on fixture scheduled on
    official_ids: tuple[int, ...] = ()


class KnockOn(NamedTuple):
    """One neighbouring fixture a postponement touches, with reasons."""

    fixture_id: int  # cascade fixture judged
    reasons: tuple[str, ...]
    days_apart: int


@_scheduling_dc(frozen=True, slots=True)
class PostponementKnockOns(BlockerVerdict):
    """Who a postponement touches: fixtures, teams, officials, venues."""

    fixture_id: int  # affected fixture in the cascade
    knock_ons: tuple[KnockOn, ...]
    notify_team_ids: tuple[int, ...]
    notify_official_ids: tuple[int, ...]
    notify_venue_ids: tuple[int, ...]


def assess_postponement_knockons(
        postponed: KnockOnFixture, neighbours: Iterable[KnockOnFixture],
        *, rest_days: int) -> PostponementKnockOns:
    """Judge which neighbouring fixtures a postponement knocks on into.

    A neighbour is touched when either side plays again inside the
    rest window, when it holds the same venue pitch on the same day,
    or when an appointed official is shared.  Notification lists are
    the union over the postponed fixture and every touched neighbour,
    so nobody learns about the move from the fixture list.
    """
    require_input(rest_days >= 0, "rest_days", "rest days must not be negative")
    postponed_day = parse_date(postponed.scheduled_on, field="scheduled_on")
    postponed_teams = {postponed.home_team_id, postponed.away_team_id}
    knock_ons: list[KnockOn] = []
    notify_teams = set(postponed_teams)
    notify_officials = set(postponed.official_ids)
    notify_venues = {postponed.venue_id} if postponed.venue_id else set()
    for neighbour in neighbours:
        if neighbour.fixture_id == postponed.fixture_id:
            continue
        neighbour_day = parse_date(neighbour.scheduled_on,
                                   field="scheduled_on")
        days_apart = abs((neighbour_day - postponed_day).days)
        assess_reasons: list[str] = []
        shared_teams = postponed_teams & {neighbour.home_team_id,
                                          neighbour.away_team_id}
        if shared_teams and days_apart <= rest_days:
            assess_reasons.append("same_team_rest")
        if (neighbour_day == postponed_day
                and neighbour.venue_id is not None
                and neighbour.venue_id == postponed.venue_id
                and neighbour.pitch == postponed.pitch):
            assess_reasons.append("same_venue_pitch")
        if set(neighbour.official_ids) & set(postponed.official_ids):
            assess_reasons.append("same_official")
        if assess_reasons:
            knock_ons.append(KnockOn(neighbour.fixture_id, tuple(assess_reasons),
                                     days_apart))
            notify_teams.update((neighbour.home_team_id,
                                 neighbour.away_team_id))
            notify_officials.update(neighbour.official_ids)
            if neighbour.venue_id:
                notify_venues.add(neighbour.venue_id)
    return PostponementKnockOns(
        fixture_id=postponed.fixture_id,
        knock_ons=tuple(sorted(knock_ons, key=lambda row: row.fixture_id)),
        notify_team_ids=tuple(sorted(notify_teams)),
        notify_official_ids=tuple(sorted(notify_officials)),
        notify_venue_ids=tuple(sorted(notify_venues)))


class RebookCandidate(NamedTuple):
    """One candidate slot for a postponed fixture, conflicts counted."""

    scheduled_on: str  # rebook candidate scheduled on
    kickoff_at: str
    venue_id: int
    pitch: int
    conflicts: tuple[str, ...] = ()


@_scheduling_dc(frozen=True, slots=True)
class RebookRanking(BlockerVerdict):
    """Candidate slots ranked feasible-first, then least disruptive."""

    ranked: tuple[RebookCandidate, ...]
    feasible_count: int
    best: RebookCandidate | None


def rank_rebook_candidates(
        postponed: KnockOnFixture,
        candidates: Iterable[RebookCandidate]) -> RebookRanking:
    """Rank rebooking slots for a postponed fixture.

    Feasible slots (no conflicts) always outrank conflicted ones;
    inside each group the least shift from the original date wins,
    then earliest kickoff, venue and pitch -- a deterministic order
    the secretary can explain, never a score nobody can reproduce.
    """
    original_day = parse_date(postponed.scheduled_on, field="scheduled_on")

    def candidate_key(candidate: RebookCandidate
                      ) -> tuple[bool, int, int, str, str, int, int]:
        candidate_day = parse_date(candidate.scheduled_on,
                                   field="scheduled_on")
        return (bool(candidate.conflicts), len(candidate.conflicts),
                abs((candidate_day - original_day).days),
                candidate.scheduled_on, candidate.kickoff_at,
                candidate.venue_id, candidate.pitch)

    ranked = tuple(sorted(candidates, key=candidate_key))
    feasible = [rank_row for rank_row in ranked if not rank_row.conflicts]
    return RebookRanking(ranked=ranked, feasible_count=len(feasible),
                         best=feasible[0] if feasible else None,
                         blockers=() if feasible else ("no_feasible_slot",))


def _knockon_row(row: Row,
                 official_ids: tuple[int, ...] = ()) -> KnockOnFixture:
    return KnockOnFixture(
        int(row["fixture_id"]), int(row["division_id"]),
        int(row["home_team_id"]), int(row["away_team_id"]),
        int(row["venue_id"]) if row["venue_id"] else None,
        int(row["pitch"]) if row["pitch"] else None,
        str(row["scheduled_on"]), official_ids)


@atomic("cascade_rebook")
def cascade_rebook(
        repo: Repository, fixture_id: int, *, horizon_days: int = 14,
        apply: bool = False, actor: str, at: str) -> dict[str, object]:
    """Postponement knock-ons plus ranked rebooking slots for a fixture.

    Preview by default: knock-ons, notification lists and candidate
    slots over the horizon at the same kickoff, venue and pitch,
    each candidate conflict-checked against stored fixtures in one
    bound query.  With ``apply`` the best feasible slot is taken
    through ``reschedule_fixture`` so every ordinary conflict rule
    still guards the write; no feasible slot refuses rather than
    forcing the fixture into a clash.
    """
    require_positive(horizon_days, "horizon_days",
                     "horizon days must be positive")
    fixture_row, division_row = repo.fixture_and_division(fixture_id)
    original_day = parse_date(str(fixture_row["scheduled_on"]),
                              field="scheduled_on")
    team_ids = [int(fixture_row["home_team_id"]),
                int(fixture_row["away_team_id"])]
    neighbour_rows = repo.store.query(
        "SELECT f.id AS fixture_id, f.division_id, f.home_team_id,"
        " f.away_team_id, f.venue_id, f.pitch, f.scheduled_on"
        " FROM fixtures f WHERE f.id != ?"
        " AND f.status IN ('scheduled','confirmed')"
        " AND f.scheduled_on >= ? AND f.scheduled_on <= ?"
        " AND (" + json_in("f.home_team_id") + " OR "
        + json_in("f.away_team_id") + " OR f.venue_id = ?)"
        " ORDER BY f.scheduled_on, f.id",
        (fixture_id,
         (original_day - timedelta(days=horizon_days)).isoformat(),
         (original_day + timedelta(days=horizon_days)).isoformat(),
         json_ids(team_ids), json_ids(team_ids),
         fixture_row["venue_id"]))
    official_rows = repo.store.query(
        "SELECT fixture_id, official_id FROM official_assignments"
        " WHERE status IN ('offered','confirmed') AND fixture_id IN"
        " (SELECT value FROM json_each(?))",
        (json_ids([fixture_id] + [int(cascade_row["fixture_id"])
                                  for cascade_row in neighbour_rows]),))
    officials_by_fixture: dict[int, list[int]] = {}
    for official_row in official_rows:
        officials_by_fixture.setdefault(
            int(official_row["fixture_id"]), []).append(
                int(official_row["official_id"]))
    postponed = _knockon_row(
        {"fixture_id": fixture_id, **fixture_row},
        tuple(officials_by_fixture.get(fixture_id, ())))
    knockons = assess_postponement_knockons(
        postponed,
        [_knockon_row(cascade_row, tuple(officials_by_fixture.get(
            int(cascade_row["fixture_id"]), ()))) for cascade_row in neighbour_rows],
        rest_days=int(division_row["rest_days"] or 0))
    cascade_candidates: list[RebookCandidate] = []
    for shift in range(1, horizon_days + 1):
        candidate_day = original_day + timedelta(days=shift)
        candidate_conflicts: list[str] = []
        for neighbour in neighbour_rows:
            neighbour_day = parse_date(str(neighbour["scheduled_on"]))
            if (neighbour_day == candidate_day
                    and neighbour["venue_id"] == fixture_row["venue_id"]
                    and neighbour["pitch"] == fixture_row["pitch"]):
                candidate_conflicts.append("venue pitch booked")
            shared = {int(neighbour["home_team_id"]),
                      int(neighbour["away_team_id"])} & set(team_ids)
            if shared and abs((neighbour_day - candidate_day).days) <= int(
                    division_row["rest_days"] or 0):
                candidate_conflicts.append("team rest")
        cascade_candidates.append(RebookCandidate(
            candidate_day.isoformat(), str(fixture_row["kickoff_at"]),
            int(fixture_row["venue_id"] or 0), int(fixture_row["pitch"] or 1),
            tuple(sorted(set(candidate_conflicts)))))
    ranking = rank_rebook_candidates(postponed, cascade_candidates)
    applied_fixture = None
    if apply:
        if ranking.best is None:
            raise RefusalError(
                "no_feasible_slot",
                f"no feasible rebooking slot within {horizon_days} days")
        applied_fixture = reschedule_fixture(
            repo, fixture_id, scheduled_on=ranking.best.scheduled_on,
            kickoff_at=ranking.best.kickoff_at, actor=actor, at=at,
            venue_id=ranking.best.venue_id or None,
            pitch=ranking.best.pitch)
    return {
        "fixture_id": fixture_id, "status": fixture_row["status"],
        "originally_on": fixture_row["scheduled_on"],
        "horizon_days": horizon_days, "applied": applied_fixture is not None,
        "applied_fixture": applied_fixture,
        "knock_ons": [cascade_row._asdict() for cascade_row in knockons.knock_ons],
        "notify_team_ids": list(knockons.notify_team_ids),
        "notify_official_ids": list(knockons.notify_official_ids),
        "notify_venue_ids": list(knockons.notify_venue_ids),
        "candidates": [cascade_row._asdict() for cascade_row in ranking.ranked],
        "feasible_count": ranking.feasible_count,
        "best": ranking.best._asdict() if ranking.best else None,
    }
