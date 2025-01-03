"""Eligibility census follow-through: expiry, transitions, quotas.

The census counts who is registered now; this module forecasts who
stops being eligible and when.  Registration expiry is bucketed by
how soon it bites, age bands are projected into next season so a
division can see who ages out before it happens, and homegrown
quota compliance is judged per team with the league shortfall
named.  Pure functions over plain facts; adapters read stored
registrations and players into them.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.eligibility_census import AGE_BANDS
from seasonline.errors import refuse_input_if as _forecast_bad
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

EXPIRY_BUCKETS = ("already_expired", "within_30_days", "within_90_days",
                  "within_180_days", "later", "no_expiry_recorded")


class ExpiryFact(NamedTuple):
    """One approved registration's eligibility end, if recorded."""

    expiry_player: str
    expiry_team: str
    expiry_until: str | None


class ExpiryForecast(NamedTuple):
    """Registration expiry buckets at a reading date."""

    forecast_buckets: tuple[tuple[str, int], ...]
    forecast_total: int
    forecast_expiring_90: int
    forecast_share_90_bp: int
    forecast_earliest: str | None
    forecast_teams_at_risk: tuple[tuple[str, int], ...]
    forecast_blockers: tuple[str, ...]


def _expiry_bucket(days_left: int | None) -> str:
    """Bucket name for days until expiry; None means unrecorded."""
    if days_left is None:
        return "no_expiry_recorded"
    if days_left < 0:
        return "already_expired"
    if days_left <= 30:
        return "within_30_days"
    if days_left <= 90:
        return "within_90_days"
    if days_left <= 180:
        return "within_180_days"
    return "later"


def registration_expiry_forecast(facts: Sequence[ExpiryFact], *,
                                 as_of: str) -> ExpiryForecast:
    """Forecast when approved registrations stop being eligible.

    Buckets are cumulative in effect but counted exclusively: a
    registration expiring in ten days sits in ``within_30_days``
    only, while ``forecast_expiring_90`` totals every expiry inside
    ninety days including already-expired ones still marked
    approved -- those block, because an approved-but-expired
    registration is a census lie.  Teams at risk are those with an
    expiry inside ninety days, worst first.
    """
    forecast_day = parse_date(as_of, field="as_of")
    forecast_counts = dict.fromkeys(EXPIRY_BUCKETS, 0)
    forecast_risk: dict[str, int] = {}
    forecast_dates: list[date] = []
    for forecast_fact in facts:
        _forecast_bad(not forecast_fact.expiry_player.strip(),
                      "expiry_player", "expiry fact must name a player")
        _forecast_bad(not forecast_fact.expiry_team.strip(),
                      "expiry_team", "expiry fact must name a team")
        if forecast_fact.expiry_until is None:
            forecast_counts["no_expiry_recorded"] += 1
            continue
        forecast_until = parse_date(forecast_fact.expiry_until,
                                    field="eligible_until")
        forecast_dates.append(forecast_until)
        forecast_days = (forecast_until - forecast_day).days
        forecast_counts[_expiry_bucket(forecast_days)] += 1
        if forecast_days <= 90:
            forecast_risk[forecast_fact.expiry_team] = \
                forecast_risk.get(forecast_fact.expiry_team, 0) + 1
    forecast_expiring_90 = sum(forecast_counts[bucket] for bucket in
                               ("already_expired", "within_30_days",
                                "within_90_days"))
    forecast_blockers = tuple(
        blocker for blocker in (
            f"approved_but_expired:{forecast_counts['already_expired']}"
            if forecast_counts["already_expired"] else "",
            f"expiry_not_recorded:{forecast_counts['no_expiry_recorded']}"
            if forecast_counts["no_expiry_recorded"] else "") if blocker)
    return ExpiryForecast(
        forecast_buckets=tuple((bucket, forecast_counts[bucket])
                               for bucket in EXPIRY_BUCKETS),
        forecast_total=len(facts),
        forecast_expiring_90=forecast_expiring_90,
        forecast_share_90_bp=basis_points_of(forecast_expiring_90, len(facts)),
        forecast_earliest=(min(forecast_dates).isoformat()
                           if forecast_dates else None),
        forecast_teams_at_risk=tuple(sorted(
            forecast_risk.items(), key=lambda item: (-item[1], item[0]))),
        forecast_blockers=forecast_blockers)


def age_band_of(age: int) -> str:
    """Census age band for one age; shared with the transition view."""
    _forecast_bad(age < 0, "forecast_age", "age must not be negative")
    if age < 16:
        return AGE_BANDS[0]
    if age <= 17:
        return AGE_BANDS[1]
    if age <= 20:
        return AGE_BANDS[2]
    if age <= 24:
        return AGE_BANDS[3]
    return AGE_BANDS[4]


def season_registration_expiry(repo: Repository, *, season_id: int,
                               as_of: str) -> dict[str, object]:
    """Expiry forecast over a season's approved registrations.

    Every approved registration contributes its recorded
    ``eligible_until`` (or its absence, which blocks as unrecorded);
    the pure forecast buckets them and names teams with expiries
    inside ninety days, so renewal work starts before eligibility
    lapses mid-season rather than after a protest.
    """
    expiry_season = repo.get("season", season_id)
    expiry_rows = repo.store.query(
        "SELECT p.full_name AS player, t.name AS team, r.eligible_until"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " JOIN teams t ON t.id = r.team_id"
        " WHERE r.season_id = ? AND r.status = 'approved'"
        " ORDER BY r.eligible_until, p.full_name", (season_id,))
    expiry_verdict = registration_expiry_forecast(tuple(
        ExpiryFact(expiry_player=str(expiry_row["player"]),
                   expiry_team=str(expiry_row["team"]),
                   expiry_until=(str(expiry_row["eligible_until"])
                                 if expiry_row["eligible_until"] is not None
                                 else None))
        for expiry_row in expiry_rows), as_of=as_of)
    return {"season_id": season_id, "season": expiry_season["name"],
            "as_of": as_of, "total": expiry_verdict.forecast_total,
            "buckets": dict(expiry_verdict.forecast_buckets),
            "expiring_within_90_days": expiry_verdict.forecast_expiring_90,
            "share_within_90_basis_points": expiry_verdict.forecast_share_90_bp,
            "earliest_expiry": expiry_verdict.forecast_earliest,
            "teams_at_risk": [{"team": expiry_team, "expiring": expiry_count}
                              for expiry_team, expiry_count
                              in expiry_verdict.forecast_teams_at_risk],
            "blockers": list(expiry_verdict.forecast_blockers)}


class TransitionFact(NamedTuple):
    """One approved player's birth date and team for projection."""

    transition_player: str
    transition_team: str
    transition_born: str


class AgeTransition(NamedTuple):
    """Age-band movement between two reading dates."""

    transition_from: str
    transition_to: str
    transition_matrix: tuple[tuple[str, str, int], ...]
    transition_moved: int
    transition_ageing_out: tuple[str, ...]
    transition_entering_senior: int
    transition_blockers: tuple[str, ...]


def age_band_transitions(facts: Sequence[TransitionFact], *, as_of: str,
                         next_on: str,
                         max_age: int | None = None) -> AgeTransition:
    """Project age-band movement from ``as_of`` to ``next_on``.

    The matrix counts players per (band now, band then) pair so a
    division sees its under-16s becoming 16-17s before registrations
    open.  ``ageing_out`` names players whose age at ``next_on``
    exceeds ``max_age`` when the division declares one -- they need
    a senior division or a release, decided before next season.
    ``next_on`` must not precede ``as_of``; projecting backwards
    would silently un-age players.
    """
    transition_day = parse_date(as_of, field="as_of")
    transition_next = parse_date(next_on, field="next_on")
    _forecast_bad(transition_next < transition_day, "transition_order",
                  "next_on must not precede as_of")
    _forecast_bad(max_age is not None and not 4 <= max_age <= 99,
                  "transition_max_age", "max_age must lie in 4..99")
    transition_counts: dict[tuple[str, str], int] = {}
    transition_out: list[str] = []
    transition_senior = 0
    for transition_fact in facts:
        _forecast_bad(not transition_fact.transition_player.strip(),
                      "transition_player", "transition fact must name a player")
        transition_born = parse_date(transition_fact.transition_born,
                                     field="date_of_birth")
        _forecast_bad(transition_born > transition_day, "transition_born",
                      "player cannot be born after the reading date")
        transition_now_age = _age_at(transition_born, transition_day)
        transition_then_age = _age_at(transition_born, transition_next)
        transition_pair = (age_band_of(transition_now_age),
                           age_band_of(transition_then_age))
        transition_counts[transition_pair] = \
            transition_counts.get(transition_pair, 0) + 1
        if max_age is not None and transition_then_age > max_age:
            transition_out.append(transition_fact.transition_player)
        if transition_pair[0] != "age_25_plus" \
                and transition_pair[1] == "age_25_plus":
            transition_senior += 1
    transition_matrix = tuple(
        (transition_from_band, transition_to_band, transition_count)
        for (transition_from_band, transition_to_band), transition_count
        in sorted(transition_counts.items(),
                  key=lambda item: (AGE_BANDS.index(item[0][0]),
                                    AGE_BANDS.index(item[0][1]))))
    return AgeTransition(
        transition_from=transition_day.isoformat(),
        transition_to=transition_next.isoformat(),
        transition_matrix=transition_matrix,
        transition_moved=sum(transition_count
                             for transition_from_band, transition_to_band,
                             transition_count in transition_matrix
                             if transition_from_band != transition_to_band),
        transition_ageing_out=tuple(sorted(transition_out)),
        transition_entering_senior=transition_senior,
        transition_blockers=((f"ageing_out:{len(transition_out)}",)
                             if transition_out else ()))


def _age_at(born: date, on: date) -> int:
    """Completed years at a date, birthday itself counting."""
    transition_years = on.year - born.year
    if (on.month, on.day) < (born.month, born.day):
        transition_years -= 1
    return transition_years


def division_age_transition(repo: Repository, division_id: int, *,
                            as_of: str, next_on: str) -> dict[str, object]:
    """Age-band transitions for a division's approved players.

    The division's declared ``max_age`` judges ageing out at
    ``next_on``; without one, nobody ages out by rule and the
    matrix alone is reported.  Players are the division's approved
    registrations, the same population the census counts, so the
    two views reconcile player for player.
    """
    transition_division = repo.get("division", division_id)
    transition_rows = repo.store.query(
        "SELECT p.full_name AS player, p.date_of_birth, t.name AS team"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " JOIN teams t ON t.id = r.team_id"
        " WHERE t.division_id = ? AND r.status = 'approved'"
        " ORDER BY p.full_name, p.id", (division_id,))
    transition_verdict = age_band_transitions(tuple(
        TransitionFact(transition_player=str(transition_row["player"]),
                       transition_team=str(transition_row["team"]),
                       transition_born=str(transition_row["date_of_birth"]))
        for transition_row in transition_rows),
        as_of=as_of, next_on=next_on,
        max_age=(int(str(transition_division["max_age"]))
                 if transition_division["max_age"] is not None else None))
    return {"division_id": division_id, "division": transition_division["name"],
            "as_of": transition_verdict.transition_from,
            "next_on": transition_verdict.transition_to,
            "players": len(transition_rows),
            "moved": transition_verdict.transition_moved,
            "ageing_out": list(transition_verdict.transition_ageing_out),
            "entering_senior": transition_verdict.transition_entering_senior,
            "blockers": list(transition_verdict.transition_blockers),
            "matrix": [{"from_band": transition_from_band,
                        "to_band": transition_to_band,
                        "players": transition_count}
                       for transition_from_band, transition_to_band,
                       transition_count in transition_verdict.transition_matrix]}


class HomegrownFact(NamedTuple):
    """One team's squad size and homegrown count for quota judging."""

    quota_team: str
    quota_squad: int
    quota_homegrown: int


class HomegrownLine(NamedTuple):
    """One team's quota position: shortfall and homegrown share."""

    line_team: str
    line_squad: int
    line_homegrown: int
    line_shortfall: int
    line_share_bp: int
    line_compliant: bool


class HomegrownBoard(NamedTuple):
    """League homegrown quota compliance, worst shortfall first."""

    quota_lines: tuple[HomegrownLine, ...]
    quota_minimum: int
    quota_compliant_teams: int
    quota_total_shortfall: int
    quota_blockers: tuple[str, ...]


def homegrown_quota_board(facts: Sequence[HomegrownFact], *,
                          quota_minimum: int = 8) -> HomegrownBoard:
    """Judge every team's homegrown count against the quota minimum.

    A team with a squad smaller than the minimum cannot comply by
    recruitment alone at current size, so its shortfall is still
    counted in full -- the board names what registration must fix,
    not what is convenient.  Homegrown above squad size refuses:
    the count cannot exceed the squad it is drawn from.
    """
    _forecast_bad(not 0 <= quota_minimum <= 40, "quota_minimum",
                  "homegrown quota minimum must lie in 0..40")
    quota_lines: list[HomegrownLine] = []
    for quota_fact in facts:
        _forecast_bad(not quota_fact.quota_team.strip(), "quota_team",
                      "quota fact must name a team")
        _forecast_bad(quota_fact.quota_squad < 0, "quota_squad",
                      "squad size must not be negative")
        _forecast_bad(not 0 <= quota_fact.quota_homegrown <= quota_fact.quota_squad,
                      "quota_homegrown", "homegrown count lies within the squad")
        quota_shortfall = max(quota_minimum - quota_fact.quota_homegrown, 0)
        quota_lines.append(HomegrownLine(
            line_team=quota_fact.quota_team, line_squad=quota_fact.quota_squad,
            line_homegrown=quota_fact.quota_homegrown,
            line_shortfall=quota_shortfall,
            line_share_bp=basis_points_of(quota_fact.quota_homegrown,
                                          quota_fact.quota_squad),
            line_compliant=quota_shortfall == 0))
    quota_lines.sort(key=lambda line: (-line.line_shortfall, line.line_team))
    quota_total_shortfall = sum(line.line_shortfall for line in quota_lines)
    return HomegrownBoard(
        quota_lines=tuple(quota_lines), quota_minimum=quota_minimum,
        quota_compliant_teams=sum(1 for line in quota_lines if line.line_compliant),
        quota_total_shortfall=quota_total_shortfall,
        quota_blockers=((f"homegrown_shortfall:{quota_total_shortfall}",)
                        if quota_total_shortfall else ()))
