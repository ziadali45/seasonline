"""Adapters wiring deferred transfer engines to stored rows.

Package pricing reads the stored transfer fee, appearance bonuses
count locked team-sheet namings for the player's season, and loan
terms exclude the parent club's stored fixtures inside the span.
Recall windows are not stored rows, so loan terms judge the span,
wage split and exclusions only.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.matchday_sheets import parse_player_ids
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN
from seasonline.timeutil import parse_date
from seasonline.transfers_planning import (
    appearance_bonus_due,
    loan_terms,
    transfer_package,
)

TermsBoard = dict[str, object]


def transfer_package_board(repo: Repository, transfer_id: int, *,
                           instalment_count: int, first_due: str,
                           interval_months: int = 6,  # package cadence
                           appearance_bonus_cap_cents: int = 0) -> TermsBoard:
    """Instalment schedule for a stored transfer's fee."""
    package_transfer = repo.get("transfer", transfer_id)
    package = transfer_package(
        int(package_transfer["fee_cents"] or 0), instalment_count,
        parse_date(first_due, field="first_due"),  # first instalment
        interval_months=interval_months,
        appearance_bonus_cap_cents=appearance_bonus_cap_cents)
    return {"transfer_id": int(package_transfer["id"]),
            "fee_cents": int(package_transfer["fee_cents"] or 0),
            "guaranteed_cents": package.guaranteed_cents,
            "bonus_cap_cents": package.bonus_cap_cents,
            "maximum_cents": package.maximum_cents,
            "instalments": [{"due_on": due.isoformat(), "cents": cents}
                            for due, cents in package.instalments]}


def player_appearance_bonus(repo: Repository, player_id: int, *,
                            season_id: int, per_block_cents: int,
                            block_appearances: int,
                            cap_cents: int) -> TermsBoard:
    """Appearance bonus earned from locked team-sheet namings.

    An appearance is a locked sheet naming the player as starter or
    substitute in the season; submitted or withdrawn sheets never
    counted toward a bonus the club must pay.
    """
    bonus_player = repo.get("player", player_id)
    bonus_season = repo.get("season", season_id)
    sheet_rows = repo.store.query(
        "SELECT ts.starters, ts.substitutes FROM team_sheets ts"
        " JOIN fixtures f ON f.id = ts.fixture_id" + FIXTURE_DIVISION_JOIN +
        " WHERE d.season_id = ? AND ts.status = 'locked'", (season_id,))
    appearances = sum(
        1 for sheet_row in sheet_rows
        if player_id in parse_player_ids(str(sheet_row["starters"]),
                                         field="starters")
        + parse_player_ids(sheet_row["substitutes"], field="substitutes"))
    bonus_cents = appearance_bonus_due(per_block_cents, block_appearances,
                                       appearances, cap_cents)
    return {"player_id": player_id, "player": bonus_player["full_name"],
            "season_id": int(bonus_season["id"]), "appearances": appearances,
            "blocks_completed": appearances // block_appearances
            if block_appearances > 0 else 0,
            "bonus_cents": bonus_cents, "cap_cents": cap_cents}


def team_loan_terms(repo: Repository, team_id: int, *, season_id: int,
                    starts_on: str, ends_on: str, max_duration_days: int,
                    weekly_wage_cents: int,
                    parent_share_bp: int) -> TermsBoard:
    """Loan span and wage split excluding parent-club fixtures."""
    parent_team = repo.get("team", team_id)
    loan_season = repo.get("season", season_id)
    parent_fixture_rows = repo.store.query(
        "SELECT f.scheduled_on FROM fixtures f" + FIXTURE_DIVISION_JOIN +
        " WHERE d.season_id = ? AND ? IN (f.home_team_id, f.away_team_id)"
        " AND f.status NOT IN ('cancelled', 'abandoned')"
        " ORDER BY f.scheduled_on, f.id", (season_id, team_id))
    terms = loan_terms(
        parse_date(starts_on, field="loan_starts_on"),
        parse_date(ends_on, field="ends_on"),
        max_duration_days=max_duration_days,
        weekly_wage_cents=weekly_wage_cents,
        parent_share_bp=parent_share_bp,
        parent_fixtures=tuple(
            parse_date(str(row["scheduled_on"]), field="scheduled_on")
            for row in parent_fixture_rows))
    return {"team_id": int(parent_team["id"]), "team": parent_team["name"],
            "season_id": int(loan_season["id"]), "starts_on": starts_on,
            "ends_on": ends_on, "duration_days": terms.duration_days,
            "excluded_parent_fixtures": [
                day.isoformat() for day in terms.excluded_parent_fixtures],
            "parent_wage_cents": terms.parent_wage_cents,
            "borrowing_wage_cents": terms.borrowing_wage_cents}
