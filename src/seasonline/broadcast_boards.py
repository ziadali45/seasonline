"""Broadcast window boards: compliance, blackout, featured.

Declared windows judge stored kickoffs; featured readiness
reads stored venue facts and points already earned, so a
fixture is never promoted on a crowd or a channel nobody
recorded.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.broadcast import MediaFixture, checked_media
from seasonline.errors import refuse_input_if as _win_bad


class WinLine(NamedTuple):
    """One fixture judged against allowed kickoff windows."""

    win_fixture_id: int
    win_division: str
    win_tier: int
    win_home: str
    win_away: str
    win_on: date
    win_kickoff_minutes: int
    win_ends_minutes: int
    win_verdict: str
    win_blockers: tuple[str, ...]


def win_lines(fixtures: Sequence[MediaFixture], *, earliest_minutes: int = 600,
              latest_minutes: int = 1260, prime_start_minutes: int = 1020,
              prime_tier: int = 1) -> tuple[WinLine, ...]:
    """Kickoff-window compliance per fixture.

    Kickoff before ``earliest_minutes`` or a finish after
    ``latest_minutes`` breaches; a top-tier fixture outside the
    prime window is ``off_prime``, the scheduling choice a
    media plan must explain, not a breach.
    """
    _win_bad(not 0 <= earliest_minutes < latest_minutes <= 1440, "media_win_span",
             "allowed kickoff window must lie inside one day")
    _win_bad(not earliest_minutes <= prime_start_minutes <= latest_minutes,
             "media_prime_start", "prime window must start inside the allowed window")
    _win_bad(not 1 <= prime_tier <= 20, "media_prime_tier",
             "prime tier must lie in 1..20")
    win_found: list[WinLine] = []
    for win_row in checked_media(fixtures):
        if win_row.media_status not in ("scheduled", "confirmed", "postponed"):
            continue
        win_ends = win_row.media_kickoff_minutes + win_row.media_match_minutes
        win_blockers = tuple(code for code, bad in (
            ("kickoff_too_early", win_row.media_kickoff_minutes < earliest_minutes),
            ("finish_too_late", win_ends > latest_minutes)) if bad)
        win_verdict = ("breach" if win_blockers else
                       "off_prime" if win_row.media_tier <= prime_tier
                       and win_row.media_kickoff_minutes < prime_start_minutes
                       else "compliant")
        win_found.append(WinLine(win_fixture_id=win_row.media_fixture_id,
            win_division=win_row.media_division, win_tier=win_row.media_tier,
            win_home=win_row.media_home, win_away=win_row.media_away,
            win_on=win_row.media_on,
            win_kickoff_minutes=win_row.media_kickoff_minutes,
            win_ends_minutes=win_ends, win_verdict=win_verdict,
            win_blockers=win_blockers))
    win_rank = {"breach": 0, "off_prime": 1, "compliant": 2}
    return tuple(sorted(win_found, key=lambda row: (win_rank[row.win_verdict],
                                                    row.win_on, row.win_fixture_id)))


class BlackLine(NamedTuple):
    """One fixture inside a declared media blackout window."""

    black_fixture_id: int
    black_division: str
    black_home: str
    black_away: str
    black_on: date
    black_kickoff_minutes: int
    black_zone: str


def black_lines(fixtures: Sequence[MediaFixture], *, blackout_on: date,
                blackout_start_minutes: int = 0,
                blackout_end_minutes: int = 1440,
                buffer_minutes: int = 0) -> tuple[BlackLine, ...]:
    """Fixtures intruding on a protected media blackout.

    A fixture whose match window overlaps the blackout on
    ``blackout_on`` breaches as ``blackout``; one only inside
    the surrounding buffer breaches as ``buffer``, so a
    protected final can demand clear air either side without
    pretending the buffer is the final itself.
    """
    _win_bad(not 0 <= blackout_start_minutes < blackout_end_minutes <= 1440,
             "media_blackout_span", "blackout window must lie inside one day")
    _win_bad(not 0 <= buffer_minutes <= 720, "media_blackout_buffer",
             "blackout buffer must lie in 0..720 minutes")
    black_found: list[BlackLine] = []
    for black_row in checked_media(fixtures):
        black_start = black_row.media_kickoff_minutes
        black_end = black_start + black_row.media_match_minutes
        if black_row.media_on == blackout_on and black_row.media_status in (
                "scheduled", "confirmed", "postponed"):
            if black_start < blackout_end_minutes and blackout_start_minutes < black_end:
                black_zone = "blackout"
            elif (black_start < blackout_end_minutes + buffer_minutes
                    and blackout_start_minutes - buffer_minutes < black_end):
                black_zone = "buffer"
            else:
                black_zone = ""
            if black_zone:
                black_found.append(BlackLine(
                    black_fixture_id=black_row.media_fixture_id,
                    black_division=black_row.media_division,
                    black_home=black_row.media_home, black_away=black_row.media_away,
                    black_on=black_row.media_on, black_kickoff_minutes=black_start,
                    black_zone=black_zone))
    return tuple(sorted(black_found, key=lambda row: (row.black_zone != "blackout",
                                                      row.black_kickoff_minutes,
                                                      row.black_fixture_id)))


class FeatLine(NamedTuple):
    """One fixture's featured-slot readiness and stakes."""

    feat_fixture_id: int
    feat_division: str
    feat_home: str
    feat_away: str
    feat_on: date
    feat_kickoff_minutes: int
    feat_venue: str | None
    feat_capacity: int | None
    feat_stakes_points: int
    feat_score: int
    feat_verdict: str
    feat_blockers: tuple[str, ...]


def feat_lines(fixtures: Sequence[MediaFixture], *, min_capacity: int = 500,
               evening_minutes: int = 1020) -> tuple[FeatLine, ...]:
    """Featured readiness: venue, floodlights and table stakes.

    Stakes are points already earned by both clubs plus a
    late-round weight; readiness needs an active venue of at
    least ``min_capacity`` and floodlights for an evening
    kickoff.  Score ranks ready fixtures, blockers name why
    the rest cannot carry a featured slot.
    """
    _win_bad(min_capacity < 0, "media_feat_capacity",
             "featured minimum capacity must not be negative")
    _win_bad(not 0 <= evening_minutes < 1440, "media_feat_evening",
             "evening threshold must lie in 0..1439 minutes")
    feat_found: list[FeatLine] = []
    for feat_row in checked_media(fixtures):
        if feat_row.media_status in ("scheduled", "confirmed"):
            feat_blockers = tuple(code for code, bad in (
                ("no_venue", feat_row.media_venue is None),
                ("venue_not_active", feat_row.media_venue is not None
                 and feat_row.media_venue_status != "active"),
                ("capacity_unknown", feat_row.media_capacity is None),
                ("capacity_below_minimum", feat_row.media_capacity is not None
                 and feat_row.media_capacity < min_capacity),
                ("no_floodlights", feat_row.media_kickoff_minutes >= evening_minutes
                 and not feat_row.media_floodlights)) if bad)
            feat_stakes = (feat_row.media_home_points + feat_row.media_away_points
                           + feat_row.media_round)
            feat_score = (feat_stakes * 10 + (feat_row.media_capacity or 0) // 100
                          - len(feat_blockers) * 100)
            feat_found.append(FeatLine(feat_fixture_id=feat_row.media_fixture_id,
                feat_division=feat_row.media_division, feat_home=feat_row.media_home,
                feat_away=feat_row.media_away, feat_on=feat_row.media_on,
                feat_kickoff_minutes=feat_row.media_kickoff_minutes,
                feat_venue=feat_row.media_venue, feat_capacity=feat_row.media_capacity,
                feat_stakes_points=feat_stakes, feat_score=feat_score,
                feat_verdict="ready" if not feat_blockers else "blocked",
                feat_blockers=feat_blockers))
    return tuple(sorted(feat_found, key=lambda row: (row.feat_verdict != "ready",
                                                     -row.feat_score, row.feat_on,
                                                     row.feat_fixture_id)))


class DispLine(NamedTuple):
    """One moved fixture's broadcast displacement knock-on."""

    disp_fixture_id: int
    disp_division: str
    disp_home: str
    disp_away: str
    disp_originally_on: date
    disp_on: date
    disp_delay_days: int
    disp_weekday_changed: bool
    disp_knock_on: int
    disp_verdict: str


def disp_lines(fixtures: Sequence[MediaFixture], *,
               turnaround_minutes: int = 30) -> tuple[DispLine, ...]:
    """Moved fixtures and the slot pressure they land in.

    Only the original date is stored, not its kickoff, so
    displacement is judged on date and weekday change plus
    how many fixtures the new window now overlaps -- the
    knock-on a broadcaster must re-plan around.
    """
    _win_bad(not 0 <= turnaround_minutes <= 240, "media_disp_turnaround",
             "displacement turnaround must lie in 0..240 minutes")
    disp_all = checked_media(fixtures)
    disp_found: list[DispLine] = []
    for disp_row in disp_all:
        if disp_row.media_originally_on is not None and (
                disp_row.media_originally_on != disp_row.media_on):
            disp_start = disp_row.media_kickoff_minutes
            disp_end = disp_start + disp_row.media_match_minutes + turnaround_minutes
            disp_knock = sum(1 for other in disp_all
                             if other.media_fixture_id != disp_row.media_fixture_id
                             and other.media_on == disp_row.media_on
                             and other.media_status in ("scheduled", "confirmed",
                                                        "postponed")
                             and other.media_kickoff_minutes < disp_end
                             and disp_start < other.media_kickoff_minutes
                             + other.media_match_minutes + turnaround_minutes)
            disp_delay = (disp_row.media_on - disp_row.media_originally_on).days
            disp_found.append(DispLine(disp_fixture_id=disp_row.media_fixture_id,
                disp_division=disp_row.media_division, disp_home=disp_row.media_home,
                disp_away=disp_row.media_away,
                disp_originally_on=disp_row.media_originally_on,
                disp_on=disp_row.media_on, disp_delay_days=disp_delay,
                disp_weekday_changed=(disp_row.media_on.weekday()
                                      != disp_row.media_originally_on.weekday()),
                disp_knock_on=disp_knock,
                disp_verdict=("clashing" if disp_knock else
                              "weekday_moved" if disp_row.media_on.weekday()
                              != disp_row.media_originally_on.weekday()
                              else "absorbed")))
    return tuple(sorted(disp_found, key=lambda row: (-row.disp_knock_on,
                                                     -abs(row.disp_delay_days),
                                                     row.disp_fixture_id)))
