"""Live gate boards over a season's stored attendance.

Attendance and capacity are stored; prices, shares and caps
are declared model parameters echoed in every board, so a
modelled gate is never read as a recorded receipt.  A season
with no fixtures refuses rather than reporting a clear gate.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import season_board, verdict_count
from seasonline.fixture_facts import gate_fixtures, require_fixture_rows, season_fixture_rows
from seasonline.repository import Repository
from seasonline.ticketing import GateFixture, capacity_lines, comp_lines, mix_lines, split_lines
from seasonline.ticketing_boards import conc_lines, fcst_lines, turn_lines


def _gate_facts(repo: Repository, season_id: int, as_of: str,
                code: str) -> tuple[GateFixture, ...]:
    """Gate facts for the season, refusing an empty calendar."""
    gate_rows = require_fixture_rows(season_fixture_rows(repo, season_id),
                                     code, season_id, as_of)
    return gate_fixtures(gate_rows)


def season_gate_capacity(repo: Repository, season_id: int, *, as_of: str,
                         ticket_cents: int = 1000,
                         sellout_bp: int = 9500) -> dict[str, object]:
    """Attendance against capacity per played fixture."""
    cap_board = capacity_lines(_gate_facts(repo, season_id, as_of,
                                           "gate_capacity_no_fixtures"),
                               ticket_cents=ticket_cents, sellout_bp=sellout_bp)
    return season_board(season_id, as_of, ticket_cents=ticket_cents,
        sellout_bp=sellout_bp, fixtures=len(cap_board),
        over_capacity=verdict_count(cap_board, "cap_verdict", "over_capacity"),
        unmeasured=verdict_count(cap_board, "cap_verdict", "unmeasured"),
        gate_cents=sum(row.cap_gate_cents or 0 for row in cap_board),
        lines=[{"fixture_id": row.cap_fixture_id, "division": row.cap_division,
                "home": row.cap_home, "away": row.cap_away,
                "on": row.cap_on.isoformat(), "venue": row.cap_venue,
                "attendance": row.cap_attendance, "capacity": row.cap_capacity,
                "fill_basis_points": row.cap_fill_basis_points,
                "headroom": row.cap_headroom, "gate_cents": row.cap_gate_cents,
                "verdict": row.cap_verdict} for row in cap_board])


def season_ticket_mix(repo: Repository, season_id: int, *, as_of: str,
                      adult_bp: int = 7000, concession_bp: int = 2000,
                      adult_cents: int = 1200,
                      concession_cents: int = 600) -> dict[str, object]:
    """Modelled ticket-category mix and yield per fixture."""
    mix_board = mix_lines(_gate_facts(repo, season_id, as_of,
                                      "ticket_mix_no_fixtures"),
                          adult_bp=adult_bp, concession_bp=concession_bp,
                          adult_cents=adult_cents, concession_cents=concession_cents)
    return season_board(season_id, as_of, adult_bp=adult_bp,
        concession_bp=concession_bp, adult_cents=adult_cents,
        concession_cents=concession_cents, fixtures=len(mix_board),
        gate_cents=sum(row.mix_gate_cents for row in mix_board),
        complimentary=sum(row.mix_complimentary for row in mix_board),
        lines=[{"fixture_id": row.mix_fixture_id, "home": row.mix_home,
                "away": row.mix_away, "on": row.mix_on.isoformat(),
                "attendance": row.mix_attendance, "adult": row.mix_adult,
                "concession": row.mix_concession,
                "complimentary": row.mix_complimentary,
                "gate_cents": row.mix_gate_cents, "yield_cents": row.mix_yield_cents,
                "paid_share_basis_points": row.mix_paid_share_basis_points,
                "verdict": row.mix_verdict} for row in mix_board])


def season_gate_split(repo: Repository, season_id: int, *, as_of: str,
                      ticket_cents: int = 1000, home_bp: int = 6000,
                      away_bp: int = 3000, levy_bp: int = 1000) -> dict[str, object]:
    """Exact home/away/levy split of each modelled gate."""
    split_board = split_lines(_gate_facts(repo, season_id, as_of,
                                          "gate_split_no_fixtures"),
                              ticket_cents=ticket_cents, home_bp=home_bp,
                              away_bp=away_bp, levy_bp=levy_bp)
    return season_board(season_id, as_of, ticket_cents=ticket_cents,
        home_bp=home_bp, away_bp=away_bp, levy_bp=levy_bp,
        fixtures=len(split_board),
        gate_cents=sum(row.split_gate_cents for row in split_board),
        home_cents=sum(row.split_home_cents for row in split_board),
        away_cents=sum(row.split_away_cents for row in split_board),
        levy_cents=sum(row.split_levy_cents for row in split_board),
        lines=[{"fixture_id": row.split_fixture_id, "home": row.split_home,
                "away": row.split_away, "on": row.split_on.isoformat(),
                "gate_cents": row.split_gate_cents,
                "home_cents": row.split_home_cents,
                "away_cents": row.split_away_cents,
                "levy_cents": row.split_levy_cents,
                "verdict": row.split_verdict} for row in split_board])


def season_complimentary_audit(repo: Repository, season_id: int, *, as_of: str,
                               comp_per_fixture: int = 20,
                               comp_cap_bp: int = 500) -> dict[str, object]:
    """Declared complimentary allocation against capacity cap."""
    comp_board = comp_lines(_gate_facts(repo, season_id, as_of,
                                        "complimentary_no_fixtures"),
                            comp_per_fixture=comp_per_fixture, comp_cap_bp=comp_cap_bp)
    return season_board(season_id, as_of, comp_per_fixture=comp_per_fixture,
        comp_cap_bp=comp_cap_bp, fixtures=len(comp_board),
        over_cap=verdict_count(comp_board, "comp_verdict", "over_cap"),
        excess_seats=sum(row.comp_excess or 0 for row in comp_board),
        lines=[{"fixture_id": row.comp_fixture_id, "home": row.comp_home,
                "away": row.comp_away, "on": row.comp_on.isoformat(),
                "capacity": row.comp_capacity, "allocated": row.comp_allocated,
                "cap": row.comp_cap, "excess": row.comp_excess,
                "share_basis_points": row.comp_share_basis_points,
                "verdict": row.comp_verdict} for row in comp_board])


def season_turnstile_variance(repo: Repository, season_id: int, *, as_of: str,
                              expected_fill_bp: int = 7500,
                              tolerance_bp: int = 1000) -> dict[str, object]:
    """Turnstile count against declared expected fill."""
    turn_board = turn_lines(_gate_facts(repo, season_id, as_of,
                                        "turnstile_no_fixtures"),
                            expected_fill_bp=expected_fill_bp,
                            tolerance_bp=tolerance_bp)
    return season_board(season_id, as_of, expected_fill_bp=expected_fill_bp,
        tolerance_bp=tolerance_bp, fixtures=len(turn_board),
        shortfalls=verdict_count(turn_board, "turn_verdict", "shortfall"),
        surges=verdict_count(turn_board, "turn_verdict", "surge"),
        lines=[{"fixture_id": row.turn_fixture_id, "home": row.turn_home,
                "away": row.turn_away, "on": row.turn_on.isoformat(),
                "expected": row.turn_expected, "actual": row.turn_actual,
                "variance": row.turn_variance,
                "variance_basis_points": row.turn_variance_basis_points,
                "verdict": row.turn_verdict} for row in turn_board])


def season_gate_concentration(repo: Repository, season_id: int, *, as_of: str,
                              ticket_cents: int = 1000,
                              dominant_bp: int = 4000) -> dict[str, object]:
    """Season gate concentration by home club."""
    conc_board = conc_lines(_gate_facts(repo, season_id, as_of,
                                        "gate_concentration_no_fixtures"),
                            ticket_cents=ticket_cents, dominant_bp=dominant_bp)
    return season_board(season_id, as_of, ticket_cents=ticket_cents,
        dominant_bp=dominant_bp, clubs=len(conc_board),
        gate_cents=sum(row.conc_gate_cents for row in conc_board),
        dominant=verdict_count(conc_board, "conc_verdict", "dominant"),
        lines=[{"home": row.conc_home, "fixtures": row.conc_fixtures,
                "attendance": row.conc_attendance, "gate_cents": row.conc_gate_cents,
                "share_basis_points": row.conc_share_basis_points,
                "cumulative_basis_points": row.conc_cumulative_basis_points,
                "verdict": row.conc_verdict} for row in conc_board])


def season_gate_forecast(repo: Repository, season_id: int, *, as_of: str,
                         ticket_cents: int = 1000,
                         min_played: int = 3) -> dict[str, object]:
    """Remaining gate forecast per division at median crowd."""
    fcst_board = fcst_lines(_gate_facts(repo, season_id, as_of,
                                        "gate_forecast_no_fixtures"),
                            ticket_cents=ticket_cents, min_played=min_played)
    return season_board(season_id, as_of, ticket_cents=ticket_cents,
        min_played=min_played, divisions=len(fcst_board),
        forecast_cents=sum(row.fcst_gate_cents or 0 for row in fcst_board),
        thin_evidence=verdict_count(fcst_board, "fcst_verdict", "thin_evidence"),
        lines=[{"division": row.fcst_division, "played": row.fcst_played,
                "remaining": row.fcst_remaining,
                "median_attendance": row.fcst_median_attendance,
                "low_attendance": row.fcst_low_attendance,
                "high_attendance": row.fcst_high_attendance,
                "gate_cents": row.fcst_gate_cents, "low_cents": row.fcst_low_cents,
                "high_cents": row.fcst_high_cents,
                "verdict": row.fcst_verdict} for row in fcst_board])
