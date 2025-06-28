"""Pathway parity across declared competition categories.

Women's, girls', men's and boys' pathways are declared category
facts -- teams, registered players and fixtures actually
scheduled -- never inferred from division names.  Parity is
each category's share of players and fixtures against a
declared target share, so a pathway with teams but no fixtures
reads as the gap it is.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _parity_bad
from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of, per_hundred_bp

__all__ = ("CategoryFact", "ParityBoard", "ParityLine", "parity_board")


class CategoryFact(NamedTuple):
    """Declared size of one pathway category this season."""

    cat_name: str
    cat_teams: int
    cat_players: int
    cat_fixtures: int
    cat_target_basis_points: int


class ParityLine(NamedTuple):
    """One category measured against its declared target share."""

    parity_line_name: str
    parity_line_teams: int
    parity_line_players: int
    parity_line_fixtures: int
    parity_line_player_share_bp: int
    parity_line_fixture_share_bp: int
    parity_line_players_per_team_bp: int
    parity_line_gap_bp: int
    parity_line_verdict: str


class ParityBoard(NamedTuple):
    """All categories with totals and below-target count."""

    parity_board_lines: tuple[ParityLine, ...]
    parity_board_total_players: int
    parity_board_total_fixtures: int
    parity_board_below_target: int


def parity_board(categories: Sequence[CategoryFact], *,
                 tolerance_bp: int = 200) -> ParityBoard:
    """Share of players/fixtures per category vs declared target."""
    _parity_bad(not categories, "parity_no_categories",
                "no pathway categories declared")
    _parity_bad(tolerance_bp < 0, "parity_tolerance_negative",
                "parity tolerance cannot be negative")
    names = [cat.cat_name for cat in categories]
    _parity_bad(len(set(names)) != len(names), "parity_category_duplicate",
                "a pathway category is declared twice")
    for cat in categories:
        refuse_negative("parity_count_negative",
                        f"category {cat.cat_name!r}",
                        cat.cat_teams, cat.cat_players, cat.cat_fixtures)
        _parity_bad(not 0 <= cat.cat_target_basis_points <= 10000,
                    "parity_target_out_of_range",
                    f"category {cat.cat_name!r} target share out of range")
    total_players = sum(cat.cat_players for cat in categories)
    total_fixtures = sum(cat.cat_fixtures for cat in categories)
    _parity_bad(total_players == 0, "parity_no_players",
                "no registered players in any category")
    lines: list[ParityLine] = []
    below = 0
    for cat in categories:
        share = basis_points_of(cat.cat_players, total_players)
        fixture_share = (basis_points_of(cat.cat_fixtures, total_fixtures)
                         if total_fixtures else 0)
        gap = share - cat.cat_target_basis_points
        if cat.cat_teams and not cat.cat_fixtures:
            verdict = "teams_without_fixtures"
        elif gap < -tolerance_bp:
            verdict = "below_target"
        elif gap > tolerance_bp:
            verdict = "above_target"
        else:
            verdict = "at_target"
        below += verdict in ("below_target", "teams_without_fixtures")
        lines.append(ParityLine(
            cat.cat_name, cat.cat_teams, cat.cat_players, cat.cat_fixtures,
            share, fixture_share,
            per_hundred_bp(cat.cat_players, cat.cat_teams)
            if cat.cat_teams else 0,
            gap, verdict))
    lines.sort(key=lambda line: line.parity_line_gap_bp)
    return ParityBoard(tuple(lines), total_players, total_fixtures, below)
