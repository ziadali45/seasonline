"""Live calendar-depth boards over stored fixtures.

Break windows are declared by the operator per call -- the
store holds no international calendar, so nothing is inferred
from fixture gaps.  Fixtures judged are the season's live
fixtures across every division.  Nothing here writes.
"""

from __future__ import annotations

from datetime import date

from seasonline.board_shapes import board_lines, season_board
from seasonline.break_density import density_board
from seasonline.errors import RefusalError
from seasonline.international_breaks import BreakFact, BreakFixture, break_board
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN, LIVE_FIXTURE_SQL, SEASON_WHERE
from seasonline.timeutil import parse_date


def _season_fixtures(repo: Repository, season_id: int) -> list[BreakFixture]:
    return [BreakFixture(int(row["id"]),
                         parse_date(str(row["scheduled_on"]),
                                    field="scheduled_on"),
                         f"{row['home']} v {row['away']}")
            for row in repo.store.query(
                "SELECT f.id, f.scheduled_on, h.name AS home, a.name AS away"
                " FROM fixtures f" + FIXTURE_DIVISION_JOIN
                + " JOIN teams h ON h.id = f.home_team_id"
                " JOIN teams a ON a.id = f.away_team_id"
                f" WHERE d.season_id = ? AND f.{LIVE_FIXTURE_SQL}"
                " ORDER BY f.scheduled_on, f.id", (season_id,))]


def season_break_clashes(repo: Repository, season_id: int, *, as_of: str,
                         break_starts_on: str, break_ends_on: str,
                         break_name: str = "international break",
                         release_days: int = 2,
                         return_days: int = 1) -> dict[str, object]:
    """Season fixtures clashing with one declared break window."""
    repo.season_at(season_id, as_of)
    window = BreakFact(break_name,
                       parse_date(break_starts_on, field="break_starts_on"),
                       parse_date(break_ends_on, field="break_ends_on"))
    board = break_board(_season_fixtures(repo, season_id), (window,),
                        release_days=release_days, return_days=return_days)
    return season_board(
        season_id, as_of, break_name=break_name,
        break_starts_on=break_starts_on, break_ends_on=break_ends_on,
        fixtures=board.break_board_fixtures, clean=board.break_board_clean,
        inside_break=board.break_board_inside_break,
        in_shoulder=board.break_board_in_shoulder,
        lines=board_lines(board.break_board_clashes,
            ("fixture", "clash_label"), ("on", lambda row: row.clash_on.isoformat()),
            ("kind", "clash_kind"),
            ("days_from_break", "clash_days_from_break")))


def season_weekend_density(repo: Repository, season_id: int, *,
                           as_of: str,
                           break_starts_on: str | None = None,
                           break_ends_on: str | None = None) -> dict[str, object]:
    """Weekend supply for the season's rounds, breaks removed."""
    season, _day = repo.season_at(season_id, as_of)
    rounds_row = repo.store.query_one(
        "SELECT MAX(f.round_number) AS rounds FROM fixtures f"
        + FIXTURE_DIVISION_JOIN + SEASON_WHERE, (season_id,))
    rounds = int(rounds_row["rounds"] or 0) if rounds_row else 0
    if not rounds:
        raise RefusalError("density_no_rounds",
            f"season {season_id} has no fixtures to count rounds from")
    spans: tuple[tuple[date, date], ...] = ()
    if break_starts_on or break_ends_on:
        if not (break_starts_on and break_ends_on):
            raise RefusalError("density_break_span_partial",
                "declare both break_starts_on and break_ends_on")
        spans = ((parse_date(break_starts_on, field="break_starts_on"),
                  parse_date(break_ends_on, field="break_ends_on")),)
    board = density_board(
        starts_on=parse_date(str(season["starts_on"]), field="starts_on"),
        ends_on=parse_date(str(season["ends_on"]), field="ends_on"),
        rounds=rounds, break_spans=spans)
    return season_board(
        season_id, as_of, rounds=board.density_board_rounds,
        total_weekends=board.density_board_total_weekends,
        available_weekends=board.density_board_available_weekends,
        spare_weekends=board.density_board_spare_weekends,
        rounds_per_weekend_bp=board.density_board_rounds_per_weekend_bp,
        verdict=board.density_board_verdict,
        lines=board_lines(board.density_board_weekends,
            ("saturday", lambda row: row.density_line_saturday.isoformat()),
            ("reason", "density_line_reason")))
