"""Anti-corruption monitoring engines over stored results.

Only stored rows are judged: final and half-time scores from
``result``, late goals from ``match-event`` minutes, referee
assignments, discipline cases and fixture statuses.  No betting,
declaration or integrity-case row is stored, so boards that need
one say so and take a declared parameter instead of inventing a
register.  Flags are triage prompts with stable codes, never a
finding against a club or official.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass as _monitor_dc
from datetime import date
from typing import NamedTuple

from seasonline.board_shapes import lower_median
from seasonline.errors import refuse_input_if as _watch_bad
from seasonline.money import basis_points_of


class ResultFact(NamedTuple):
    """One fixture's stored scoreline facts, clubs already named."""

    res_fixture_id: int
    res_division: str
    res_home: str
    res_away: str
    res_on: date
    res_status: str
    res_home_score: int | None = None
    res_away_score: int | None = None
    res_home_half: int | None = None
    res_away_half: int | None = None
    res_late_home_goals: int = 0
    res_late_away_goals: int = 0
    res_result_status: str | None = None


def checked_results(facts: Sequence[ResultFact]) -> tuple[ResultFact, ...]:
    """Result facts in date order, refusing malformed scorelines.

    A half-time score above the final score, or late goals above
    the final score, cannot describe the same match; refusing
    here keeps every pattern board from flagging a data error as
    an integrity signal.  Missing half scores stay missing.
    """
    _watch_bad(not facts, "watch_results_empty", "at least one result fact is required")
    _watch_bad(any(row.res_fixture_id < 1 for row in facts), "watch_fixture_id",
               "result fixture id must be positive")
    _watch_bad(len({row.res_fixture_id for row in facts}) != len(facts),
               "watch_fixture_duplicate", "result fixture ids must be unique")
    _watch_bad(any(not row.res_division.strip() or not row.res_home.strip()
                   or not row.res_away.strip() for row in facts), "watch_names_blank",
               "result division and clubs must be named")
    _watch_bad(any(row.res_home == row.res_away for row in facts), "watch_club_self",
               "a club cannot play itself in a monitored result")
    _watch_bad(any(not row.res_status.strip()
                   or (row.res_result_status is not None
                       and not row.res_result_status.strip()) for row in facts),
               "watch_status_blank", "fixture and result statuses must be named")
    _watch_bad(any((row.res_home_score is None) != (row.res_away_score is None)
                   for row in facts), "watch_score_partial",
               "a stored scoreline names both scores or neither")
    _watch_bad(any(score is not None and score < 0 for row in facts
                   for score in (row.res_home_score, row.res_away_score,
                                 row.res_home_half, row.res_away_half)),
               "watch_score_negative", "stored scores must not be negative")
    _watch_bad(any((row.res_home_half is not None and row.res_home_score is not None
                   and row.res_home_half > row.res_home_score)
                   or (row.res_away_half is not None and row.res_away_score is not None
                   and row.res_away_half > row.res_away_score) for row in facts),
               "watch_half_above_final", "half-time score cannot exceed the final score")
    _watch_bad(any(row.res_late_home_goals < 0 or row.res_late_away_goals < 0
                   or (row.res_home_score is not None
                   and row.res_late_home_goals > row.res_home_score)
                   or (row.res_away_score is not None
                   and row.res_late_away_goals > row.res_away_score) for row in facts),
               "watch_late_goals", "late goals cannot exceed the final score")
    return tuple(sorted(facts, key=lambda row: (row.res_on, row.res_fixture_id)))


class PatternLine(NamedTuple):
    """One played result judged against its division distribution."""

    pat_fixture_id: int
    pat_division: str
    pat_home: str
    pat_away: str
    pat_on: date
    pat_home_score: int
    pat_away_score: int
    pat_margin: int
    pat_total_goals: int
    pat_median_total: int
    pat_median_margin: int
    pat_late_goals: int
    pat_late_share_bp: int
    pat_second_half_home: int | None
    pat_second_half_away: int | None
    pat_half_recorded: bool
    pat_flags: tuple[str, ...]
    pat_severity: int
    pat_verdict: str


_FLAG_WEIGHTS = {"blowout": 3, "scoreline_outlier": 2, "late_swing": 3,
                 "late_flurry": 2, "disputed_result": 2,
                 "draw_from_two_down": 2}


def _leader(home: int, away: int) -> int:
    """Signed leader: 1 home, -1 away, 0 level."""
    return (home > away) - (home < away)


def checked_pattern_thresholds(*, blowout_margin: int, outlier_bp: int,
                               late_flurry_goals: int) -> None:
    """Declared pattern thresholds, refused outside their ranges."""
    _watch_bad(not 1 <= blowout_margin <= 20, "watch_blowout_margin",
               "blowout margin must lie in 1..20 goals")
    _watch_bad(not 10000 <= outlier_bp <= 100000, "watch_outlier_bp",
               "outlier multiple must lie in 10000..100000 basis points")
    _watch_bad(not 1 <= late_flurry_goals <= 20, "watch_late_flurry",
               "late flurry floor must lie in 1..20 goals")


def pattern_lines(facts: Sequence[ResultFact], *, blowout_margin: int = 4,
                  outlier_bp: int = 20000, late_flurry_goals: int = 3
                  ) -> tuple[PatternLine, ...]:
    """Unusual scorelines per played fixture, severest first.

    A blowout is a margin at the declared floor; a scoreline
    outlier is a goal total at the declared multiple of its own
    division's median total (exact basis-point comparison, so a
    high-scoring division is not flagged for being itself); a
    late swing needs stored half scores whose leader differs
    from the final leader, and a late flurry counts stored
    match-event goals from the seventy-fifth minute, and a draw
    rescued from two goals down at half time flags as its own
    comeback pattern.  Second-half goals and the late-goal share
    of the total ride beside the flags; a missing half score is
    reported unmeasured, never read as level.
    """
    checked_pattern_thresholds(blowout_margin=blowout_margin, outlier_bp=outlier_bp,
                               late_flurry_goals=late_flurry_goals)
    played = [result for result in checked_results(facts)
              if result.res_status == "played" and result.res_home_score is not None
              and result.res_result_status != "void"]
    division_totals: dict[str, list[int]] = {}
    division_margins: dict[str, list[int]] = {}
    for played_result in played:
        division_totals.setdefault(played_result.res_division, []).append(
            (played_result.res_home_score or 0) + (played_result.res_away_score or 0))
        division_margins.setdefault(played_result.res_division, []).append(
            abs((played_result.res_home_score or 0)
                - (played_result.res_away_score or 0)))
    found: list[PatternLine] = []
    for result in played:
        home = result.res_home_score or 0
        away = result.res_away_score or 0
        margin = abs(home - away)
        total = home + away
        median_total = lower_median(division_totals[result.res_division]) or 0
        median_margin = lower_median(division_margins[result.res_division]) or 0
        late = result.res_late_home_goals + result.res_late_away_goals
        half_recorded = result.res_home_half is not None and result.res_away_half is not None
        pattern_flags: list[str] = []
        if margin >= blowout_margin:
            pattern_flags.append("blowout")
        if median_total and total * 10000 >= median_total * outlier_bp and total > median_total:
            pattern_flags.append("scoreline_outlier")
        if half_recorded and _leader(result.res_home_half or 0, result.res_away_half or 0) \
                != _leader(home, away):
            pattern_flags.append("late_swing")
        if half_recorded and home == away and abs(
                (result.res_home_half or 0) - (result.res_away_half or 0)) >= 2:
            pattern_flags.append("draw_from_two_down")
        if late >= late_flurry_goals:
            pattern_flags.append("late_flurry")
        if result.res_result_status == "disputed":
            pattern_flags.append("disputed_result")
        severity = sum(_FLAG_WEIGHTS[flag] for flag in pattern_flags)
        found.append(PatternLine(pat_fixture_id=result.res_fixture_id,
            pat_division=result.res_division, pat_home=result.res_home, pat_away=result.res_away,
            pat_on=result.res_on, pat_home_score=home, pat_away_score=away,
            pat_margin=margin, pat_total_goals=total, pat_median_total=median_total,
            pat_median_margin=median_margin, pat_late_goals=late,
            pat_late_share_bp=basis_points_of(late, total),
            pat_second_half_home=(home - (result.res_home_half or 0)
                                  if half_recorded else None),
            pat_second_half_away=(away - (result.res_away_half or 0)
                                  if half_recorded else None),
            pat_half_recorded=half_recorded, pat_flags=tuple(pattern_flags),
            pat_severity=severity,
            pat_verdict="flagged" if pattern_flags else "clear" if half_recorded else "unmeasured"))
    return tuple(sorted(found, key=lambda result: (-result.pat_severity, -result.pat_margin,
                                                result.pat_on, result.pat_fixture_id)))


@_monitor_dc(frozen=True, slots=True)
class PairingFact:
    """One official's stored appointments involving one club."""

    pair_official_id: int
    pair_official: str
    pair_club: str
    pair_appointments: int
    pair_home_appointments: int = 0
    pair_affiliated: bool = False


@_monitor_dc(frozen=True, slots=True)
class PairingLine(PairingFact):
    """One official-club pairing against the official's total."""

    pair_official_total: int = 0
    pair_share_basis_points: int = 0
    pair_home_share_basis_points: int = 0
    pair_away_appointments: int = 0
    pair_away_share_basis_points: int = 0
    pair_flags: tuple[str, ...] = ()
    pair_verdict: str = "routine"


def pairing_lines(facts: Sequence[PairingFact], *, min_appointments: int = 3,
                  concentrated_bp: int = 4000) -> tuple[PairingLine, ...]:
    """Referee-club repeat pairing concentration, heaviest first.

    Repeat appointments are normal in a small panel, so a pairing
    is only ``concentrated`` at both the declared appointment
    floor and share of that official's season; an affiliated
    club pairing is flagged at any count because assignment
    rules already refuse it, so its presence is drift to audit.
    A pairing seen only away from the club flags as the mirror
    of the home-only pattern, with exact away counts beside it.
    """
    _watch_bad(not facts, "watch_pairings_empty", "at least one pairing fact is required")
    _watch_bad(not 1 <= min_appointments <= 100, "watch_pairing_floor",
               "pairing floor must lie in 1..100 appointments")
    _watch_bad(not 1 <= concentrated_bp <= 10000, "watch_pairing_share",
               "concentrated share must lie in 1..10000 basis points")
    _watch_bad(any(pairing.pair_official_id < 1 or not pairing.pair_official.strip()
                   or not pairing.pair_club.strip() for pairing in facts), "watch_pairing_names",
               "pairing official and club must be named")
    _watch_bad(any(pairing.pair_appointments < 1 or pairing.pair_home_appointments < 0
                   or pairing.pair_home_appointments > pairing.pair_appointments
                   for pairing in facts), "watch_pairing_counts",
               "pairing appointments must be positive and home within total")
    _watch_bad(len({(pairing.pair_official_id, pairing.pair_club)
                    for pairing in facts}) != len(facts),
               "watch_pairing_duplicate", "official-club pairings must be unique")
    official_totals: dict[int, int] = {}
    for counted in facts:
        official_totals[counted.pair_official_id] = \
            official_totals.get(counted.pair_official_id, 0) + counted.pair_appointments
    found: list[PairingLine] = []
    for pairing in facts:
        total = official_totals[pairing.pair_official_id]
        share = basis_points_of(pairing.pair_appointments, total)
        pairing_flags: list[str] = []
        if pairing.pair_affiliated:
            pairing_flags.append("affiliated_pairing")
        if pairing.pair_appointments >= min_appointments and share >= concentrated_bp:
            pairing_flags.append("repeat_concentration")
        if pairing.pair_appointments >= min_appointments:
            if pairing.pair_home_appointments == pairing.pair_appointments:
                pairing_flags.append("home_only_pairing")
            if not pairing.pair_home_appointments:
                pairing_flags.append("away_only_pairing")
        found.append(PairingLine(pair_official_id=pairing.pair_official_id,
            pair_official=pairing.pair_official, pair_club=pairing.pair_club,
            pair_appointments=pairing.pair_appointments, pair_official_total=total,
            pair_share_basis_points=share,
            pair_home_appointments=pairing.pair_home_appointments,
            pair_home_share_basis_points=basis_points_of(
                pairing.pair_home_appointments, pairing.pair_appointments),
            pair_away_appointments=(pairing.pair_appointments
                                    - pairing.pair_home_appointments),
            pair_away_share_basis_points=basis_points_of(
                pairing.pair_appointments - pairing.pair_home_appointments,
                pairing.pair_appointments),
            pair_affiliated=pairing.pair_affiliated, pair_flags=tuple(pairing_flags),
            pair_verdict="flagged" if pairing_flags else "routine"))
    return tuple(sorted(found, key=lambda pairing: (-len(pairing.pair_flags),
        -pairing.pair_share_basis_points, -pairing.pair_appointments, pairing.pair_official,
        pairing.pair_club)))
