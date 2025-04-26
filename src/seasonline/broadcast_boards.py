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
