"""Live media boards over a season's stored kickoffs.

Windows, blackouts and thresholds are declared parameters
echoed in every board; venue floodlights, capacity, status
and earned points are stored facts.  A season with no
fixtures refuses rather than reporting a clear schedule.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import season_board, verdict_count
from seasonline.broadcast import MediaFixture, bal_lines, eve_lines, slot_lines
from seasonline.broadcast_boards import black_lines, disp_lines, feat_lines, win_lines
from seasonline.fixture_facts import (
    media_fixtures,
    require_fixture_rows,
    season_fixture_rows,
    team_points,
)
from seasonline.repository import Repository
from seasonline.timeutil import parse_date, time_of


def _media_facts(repo: Repository, season_id: int, as_of: str,
                 code: str) -> tuple[MediaFixture, ...]:
    """Media facts for the season, refusing an empty calendar."""
    media_rows = require_fixture_rows(season_fixture_rows(repo, season_id),
                                      code, season_id, as_of)
    return media_fixtures(media_rows, team_points(repo, season_id))


def season_broadcast_slots(repo: Repository, season_id: int, *, as_of: str,
                           turnaround_minutes: int = 30) -> dict[str, object]:
    """Overlapping fixture windows one slot cannot carry."""
    slot_board = slot_lines(_media_facts(repo, season_id, as_of,
                                         "broadcast_slots_no_fixtures"),
                            turnaround_minutes=turnaround_minutes)
    return season_board(season_id, as_of, turnaround_minutes=turnaround_minutes,
        slots=len(slot_board),
        cross_division=verdict_count(slot_board, "slot_verdict", "cross_division"),
        lines=[{"on": row.slot_on.isoformat(),
                "starts_at": time_of(row.slot_starts_minutes),
                "ends_at": time_of(min(row.slot_ends_minutes, 1440)),
                "fixture_ids": list(row.slot_fixture_ids),
                "divisions": list(row.slot_divisions),
                "overlap_minutes": row.slot_overlap_minutes,
                "verdict": row.slot_verdict} for row in slot_board])


def season_kickoff_windows(repo: Repository, season_id: int, *, as_of: str,
                           earliest_minutes: int = 600,
                           latest_minutes: int = 1260,
                           prime_start_minutes: int = 1020,
                           prime_tier: int = 1) -> dict[str, object]:
    """Kickoff-window compliance per fixture."""
    win_board = win_lines(_media_facts(repo, season_id, as_of,
                                       "kickoff_windows_no_fixtures"),
                          earliest_minutes=earliest_minutes,
                          latest_minutes=latest_minutes,
                          prime_start_minutes=prime_start_minutes,
                          prime_tier=prime_tier)
    return season_board(season_id, as_of, earliest_minutes=earliest_minutes,
        latest_minutes=latest_minutes, prime_start_minutes=prime_start_minutes,
        prime_tier=prime_tier, fixtures=len(win_board),
        breaches=verdict_count(win_board, "win_verdict", "breach"),
        off_prime=verdict_count(win_board, "win_verdict", "off_prime"),
        lines=[{"fixture_id": row.win_fixture_id, "division": row.win_division,
                "tier": row.win_tier, "home": row.win_home, "away": row.win_away,
                "on": row.win_on.isoformat(),
                "kickoff_at": time_of(row.win_kickoff_minutes),
                "ends_at": time_of(min(row.win_ends_minutes, 1440)),
                "verdict": row.win_verdict,
                "blockers": list(row.win_blockers)} for row in win_board])


def season_media_blackout(repo: Repository, season_id: int, *, as_of: str,
                          blackout_on: str, blackout_start_minutes: int = 0,
                          blackout_end_minutes: int = 1440,
                          buffer_minutes: int = 0) -> dict[str, object]:
    """Fixtures intruding on a declared media blackout."""
    black_board = black_lines(_media_facts(repo, season_id, as_of,
                                           "media_blackout_no_fixtures"),
                              blackout_on=parse_date(blackout_on,
                                                     field="blackout_on"),
                              blackout_start_minutes=blackout_start_minutes,
                              blackout_end_minutes=blackout_end_minutes,
                              buffer_minutes=buffer_minutes)
    return season_board(season_id, as_of, blackout_on=blackout_on,
        blackout_start_minutes=blackout_start_minutes,
        blackout_end_minutes=blackout_end_minutes, buffer_minutes=buffer_minutes,
        intrusions=len(black_board),
        lines=[{"fixture_id": row.black_fixture_id, "division": row.black_division,
                "home": row.black_home, "away": row.black_away,
                "on": row.black_on.isoformat(),
                "kickoff_at": time_of(row.black_kickoff_minutes),
                "zone": row.black_zone} for row in black_board])


def season_featured_fixtures(repo: Repository, season_id: int, *, as_of: str,
                             min_capacity: int = 500,
                             evening_minutes: int = 1020) -> dict[str, object]:
    """Featured-slot readiness ranked by stakes and venue."""
    feat_board = feat_lines(_media_facts(repo, season_id, as_of,
                                         "featured_no_fixtures"),
                            min_capacity=min_capacity,
                            evening_minutes=evening_minutes)
    return season_board(season_id, as_of, min_capacity=min_capacity,
        evening_minutes=evening_minutes, fixtures=len(feat_board),
        ready=verdict_count(feat_board, "feat_verdict", "ready"),
        lines=[{"fixture_id": row.feat_fixture_id, "division": row.feat_division,
                "home": row.feat_home, "away": row.feat_away,
                "on": row.feat_on.isoformat(),
                "kickoff_at": time_of(row.feat_kickoff_minutes),
                "venue": row.feat_venue, "capacity": row.feat_capacity,
                "stakes_points": row.feat_stakes_points, "score": row.feat_score,
                "verdict": row.feat_verdict,
                "blockers": list(row.feat_blockers)} for row in feat_board])


def season_broadcast_displacement(repo: Repository, season_id: int, *, as_of: str,
                                  turnaround_minutes: int = 30) -> dict[str, object]:
    """Moved fixtures and the slot pressure they land in."""
    disp_board = disp_lines(_media_facts(repo, season_id, as_of,
                                         "broadcast_displacement_no_fixtures"),
                            turnaround_minutes=turnaround_minutes)
    return season_board(season_id, as_of, turnaround_minutes=turnaround_minutes,
        moved=len(disp_board),
        clashing=verdict_count(disp_board, "disp_verdict", "clashing"),
        lines=[{"fixture_id": row.disp_fixture_id, "division": row.disp_division,
                "home": row.disp_home, "away": row.disp_away,
                "originally_on": row.disp_originally_on.isoformat(),
                "on": row.disp_on.isoformat(), "delay_days": row.disp_delay_days,
                "weekday_changed": row.disp_weekday_changed,
                "knock_on": row.disp_knock_on,
                "verdict": row.disp_verdict} for row in disp_board])


def season_evening_floodlights(repo: Repository, season_id: int, *, as_of: str,
                               evening_minutes: int = 1020,
                               latest_finish_minutes: int = 1380) -> dict[str, object]:
    """Evening fixtures that cannot be played under lights."""
    eve_board = eve_lines(_media_facts(repo, season_id, as_of,
                                       "evening_floodlights_no_fixtures"),
                          evening_minutes=evening_minutes,
                          latest_finish_minutes=latest_finish_minutes)
    return season_board(season_id, as_of, evening_minutes=evening_minutes,
        latest_finish_minutes=latest_finish_minutes, fixtures=len(eve_board),
        blocked=verdict_count(eve_board, "eve_verdict", "blocked"),
        lines=[{"fixture_id": row.eve_fixture_id, "division": row.eve_division,
                "home": row.eve_home, "away": row.eve_away,
                "on": row.eve_on.isoformat(),
                "kickoff_at": time_of(row.eve_kickoff_minutes),
                "ends_at": time_of(min(row.eve_ends_minutes, 1440)),
                "venue": row.eve_venue, "verdict": row.eve_verdict,
                "blockers": list(row.eve_blockers)} for row in eve_board])


def season_slot_balance(repo: Repository, season_id: int, *, as_of: str,
                        prime_start_minutes: int = 1020,
                        prime_end_minutes: int = 1200,
                        max_prime_share_bp: int = 6000) -> dict[str, object]:
    """Prime-slot exposure balance per club."""
    bal_board = bal_lines(_media_facts(repo, season_id, as_of,
                                       "slot_balance_no_fixtures"),
                          prime_start_minutes=prime_start_minutes,
                          prime_end_minutes=prime_end_minutes,
                          max_prime_share_bp=max_prime_share_bp)
    return season_board(season_id, as_of, prime_start_minutes=prime_start_minutes,
        prime_end_minutes=prime_end_minutes, max_prime_share_bp=max_prime_share_bp,
        clubs=len(bal_board),
        prime_heavy=verdict_count(bal_board, "bal_verdict", "prime_heavy"),
        prime_starved=verdict_count(bal_board, "bal_verdict", "prime_starved"),
        lines=[{"club": row.bal_club, "fixtures": row.bal_fixtures,
                "prime": row.bal_prime, "evening": row.bal_evening,
                "daytime": row.bal_daytime,
                "prime_share_basis_points": row.bal_prime_share_basis_points,
                "verdict": row.bal_verdict} for row in bal_board])
