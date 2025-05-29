"""Live media boards over a season's stored kickoffs.

Windows, blackouts and thresholds are declared parameters
echoed in every board; venue floodlights, capacity, status
and earned points are stored facts.  A season with no
fixtures refuses rather than reporting a clear schedule.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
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
    media_rows = require_fixture_rows(season_fixture_rows(repo, season_id), code, season_id, as_of)
    return media_fixtures(media_rows, team_points(repo, season_id))


def season_broadcast_slots(repo: Repository, season_id: int, *, as_of: str,
                           turnaround_minutes: int = 30) -> dict[str, object]:
    """Overlapping fixture windows one slot cannot carry."""
    slot_board = slot_lines(_media_facts(repo, season_id, as_of, "broadcast_slots_no_fixtures"),
                            turnaround_minutes=turnaround_minutes)
    return season_board(season_id, as_of, turnaround_minutes=turnaround_minutes,
        slots=len(slot_board),
        cross_division=verdict_count(slot_board, "slot_verdict", "cross_division"),
        lines=board_lines(slot_board, ("on", lambda row: row.slot_on.isoformat()),
            ("starts_at", lambda row: time_of(row.slot_starts_minutes)),
            ("ends_at", lambda row: time_of(min(row.slot_ends_minutes, 1440))),
            ("fixture_ids", lambda row: list(row.slot_fixture_ids)),
            ("divisions", lambda row: list(row.slot_divisions)),
            ("overlap_minutes", "slot_overlap_minutes"),
            ("verdict", "slot_verdict")))


def season_kickoff_windows(repo: Repository, season_id: int, *, as_of: str,
                           earliest_minutes: int = 600,
                           latest_minutes: int = 1260, prime_start_minutes: int = 1020,
                           prime_tier: int = 1) -> dict[str, object]:
    """Kickoff-window compliance per fixture."""
    win_board = win_lines(_media_facts(repo, season_id, as_of, "kickoff_windows_no_fixtures"),
                          earliest_minutes=earliest_minutes,
                          latest_minutes=latest_minutes, prime_start_minutes=prime_start_minutes,
                          prime_tier=prime_tier)
    return season_board(season_id, as_of, earliest_minutes=earliest_minutes,
        latest_minutes=latest_minutes, prime_start_minutes=prime_start_minutes,
        prime_tier=prime_tier, fixtures=len(win_board),
        breaches=verdict_count(win_board, "win_verdict", "breach"),
        off_prime=verdict_count(win_board, "win_verdict", "off_prime"),
        lines=board_lines(win_board, ("fixture_id", "win_fixture_id"),
            ("division", "win_division"), ("tier", "win_tier"), ("home", "win_home"),
            ("away", "win_away"),
            ("on", lambda row: row.win_on.isoformat()),
            ("kickoff_at", lambda row: time_of(row.win_kickoff_minutes)),
            ("ends_at", lambda row: time_of(min(row.win_ends_minutes, 1440))),
            ("verdict", "win_verdict"),
            ("blockers", lambda row: list(row.win_blockers))))


def season_media_blackout(repo: Repository, season_id: int, *, as_of: str,
                          blackout_on: str, blackout_start_minutes: int = 0,
                          blackout_end_minutes: int = 1440,
                          buffer_minutes: int = 0) -> dict[str, object]:
    """Fixtures intruding on a declared media blackout."""
    black_board = black_lines(_media_facts(repo, season_id, as_of, "media_blackout_no_fixtures"),
                              blackout_on=parse_date(blackout_on, field="blackout_on"),
                              blackout_start_minutes=blackout_start_minutes,
                              blackout_end_minutes=blackout_end_minutes,
                              buffer_minutes=buffer_minutes)
    return season_board(season_id, as_of, blackout_on=blackout_on,
        blackout_start_minutes=blackout_start_minutes,
        blackout_end_minutes=blackout_end_minutes, buffer_minutes=buffer_minutes,
        intrusions=len(black_board),
        lines=board_lines(black_board, ("fixture_id", "black_fixture_id"),
            ("division", "black_division"), ("home", "black_home"), ("away", "black_away"),
            ("on", lambda row: row.black_on.isoformat()),
            ("kickoff_at", lambda row: time_of(row.black_kickoff_minutes)),
            ("zone", "black_zone")))


def season_featured_fixtures(repo: Repository, season_id: int, *, as_of: str,
                             min_capacity: int = 500,
                             evening_minutes: int = 1020) -> dict[str, object]:
    """Featured-slot readiness ranked by stakes and venue."""
    feat_board = feat_lines(_media_facts(repo, season_id, as_of, "featured_no_fixtures"),
                            min_capacity=min_capacity,
                            evening_minutes=evening_minutes)
    return season_board(season_id, as_of, min_capacity=min_capacity,
        evening_minutes=evening_minutes, fixtures=len(feat_board),
        ready=verdict_count(feat_board, "feat_verdict", "ready"),
        lines=board_lines(feat_board, ("fixture_id", "feat_fixture_id"),
            ("division", "feat_division"), ("home", "feat_home"), ("away", "feat_away"),
            ("on", lambda row: row.feat_on.isoformat()),
            ("kickoff_at", lambda row: time_of(row.feat_kickoff_minutes)),
            ("venue", "feat_venue"), ("capacity", "feat_capacity"),
            ("stakes_points", "feat_stakes_points"), ("score", "feat_score"),
            ("verdict", "feat_verdict"),
            ("blockers", lambda row: list(row.feat_blockers))))


def season_broadcast_displacement(repo: Repository, season_id: int, *, as_of: str,
                                  turnaround_minutes: int = 30) -> dict[str, object]:
    """Moved fixtures and the slot pressure they land in."""
    disp_board = disp_lines(_media_facts(repo, season_id, as_of,
                                         "broadcast_displacement_no_fixtures"),
                            turnaround_minutes=turnaround_minutes)
    return season_board(season_id, as_of, turnaround_minutes=turnaround_minutes,
        moved=len(disp_board),
        clashing=verdict_count(disp_board, "disp_verdict", "clashing"),
        lines=board_lines(disp_board, ("fixture_id", "disp_fixture_id"),
            ("division", "disp_division"), ("home", "disp_home"), ("away", "disp_away"),
            ("originally_on", lambda row: row.disp_originally_on.isoformat()),
            ("on", lambda row: row.disp_on.isoformat()),
            ("delay_days", "disp_delay_days"), ("weekday_changed", "disp_weekday_changed"),
            ("knock_on", "disp_knock_on"),
            ("verdict", "disp_verdict")))


def season_evening_floodlights(repo: Repository, season_id: int, *, as_of: str,
                               evening_minutes: int = 1020,
                               latest_finish_minutes: int = 1380) -> dict[str, object]:
    """Evening fixtures that cannot be played under lights."""
    eve_board = eve_lines(_media_facts(repo, season_id, as_of, "evening_floodlights_no_fixtures"),
                          evening_minutes=evening_minutes,
                          latest_finish_minutes=latest_finish_minutes)
    return season_board(season_id, as_of, evening_minutes=evening_minutes,
        latest_finish_minutes=latest_finish_minutes, fixtures=len(eve_board),
        blocked=verdict_count(eve_board, "eve_verdict", "blocked"),
        lines=board_lines(eve_board, ("fixture_id", "eve_fixture_id"),
            ("division", "eve_division"), ("home", "eve_home"), ("away", "eve_away"),
            ("on", lambda row: row.eve_on.isoformat()),
            ("kickoff_at", lambda row: time_of(row.eve_kickoff_minutes)),
            ("ends_at", lambda row: time_of(min(row.eve_ends_minutes, 1440))),
            ("venue", "eve_venue"), ("verdict", "eve_verdict"),
            ("blockers", lambda row: list(row.eve_blockers))))


def season_slot_balance(repo: Repository, season_id: int, *, as_of: str,
                        prime_start_minutes: int = 1020, prime_end_minutes: int = 1200,
                        max_prime_share_bp: int = 6000) -> dict[str, object]:
    """Prime-slot exposure balance per club."""
    bal_board = bal_lines(_media_facts(repo, season_id, as_of, "slot_balance_no_fixtures"),
                          prime_start_minutes=prime_start_minutes,
                          prime_end_minutes=prime_end_minutes,
                          max_prime_share_bp=max_prime_share_bp)
    return season_board(season_id, as_of, prime_start_minutes=prime_start_minutes,
        prime_end_minutes=prime_end_minutes, max_prime_share_bp=max_prime_share_bp,
        clubs=len(bal_board),
        prime_heavy=verdict_count(bal_board, "bal_verdict", "prime_heavy"),
        prime_starved=verdict_count(bal_board, "bal_verdict", "prime_starved"),
        lines=board_lines(bal_board, ("club", "bal_club"),
            ("fixtures", "bal_fixtures"), ("prime", "bal_prime"), ("evening", "bal_evening"),
            ("daytime", "bal_daytime"),
            ("prime_share_basis_points", "bal_prime_share_basis_points"),
            ("verdict", "bal_verdict")))
