"""One-row eligibility summary views over the forecast engines.

Boards and reports read these rows instead of re-deriving counts
from verdict tuples, so the census follow-through, expiry,
homegrown, pathway, availability and position-depth boards all
present the same numbers the pure engines judged.
"""

from __future__ import annotations

from collections.abc import Sequence

from seasonline.eligibility_depth import (
    availability_depth,
    homegrown_pathway_forecast,
    registration_window_risk,
    squad_position_depth,
    team_squad_depth,
)
from seasonline.eligibility_forecast import (
    ExpiryFact,
    HomegrownFact,
    TransitionFact,
    age_band_transitions,
    division_age_transition,
    division_census_followthrough,
    homegrown_quota_board,
    registration_expiry_forecast,
    season_homegrown_board,
    season_registration_expiry,
    squad_age_profile,
)
from seasonline.repository import Repository


def squad_age_profile_summary(ages: Sequence[int], *,
                              youth_max_age: int = 20,
                              veteran_min_age: int = 30,
                              min_squad: int = 11) -> dict[str, object]:
    """One-row squad age profile for boards and reports."""
    profile_verdict = squad_age_profile(
        ages, youth_max_age=youth_max_age,
        veteran_min_age=veteran_min_age, min_squad=min_squad)
    return {"players": profile_verdict.profile_players,
            "mean_age_basis_points": profile_verdict.profile_mean_age_bp,
            "median_age": profile_verdict.profile_median_age,
            "youth_share_basis_points":
                profile_verdict.profile_youth_share_bp,
            "veteran_share_basis_points":
                profile_verdict.profile_veteran_share_bp,
            "age_span": profile_verdict.profile_age_span,
            "blockers": list(profile_verdict.profile_blockers)}


def expiry_forecast_summary(facts: Sequence[ExpiryFact], *,
                            as_of: str) -> dict[str, object]:
    """One-row registration expiry forecast for boards."""
    expiry_verdict = registration_expiry_forecast(facts, as_of=as_of)
    return {"as_of": as_of, "registrations": expiry_verdict.forecast_total,
            "buckets": dict(expiry_verdict.forecast_buckets),
            "expiring_within_90_days": expiry_verdict.forecast_expiring_90,
            "share_within_90_basis_points":
                expiry_verdict.forecast_share_90_bp,
            "earliest_expiry": expiry_verdict.forecast_earliest,
            "teams_at_risk": [{"team": team, "expiring": count} for team, count
                              in expiry_verdict.forecast_teams_at_risk],
            "blockers": list(expiry_verdict.forecast_blockers)}


def homegrown_board_summary(facts: Sequence[HomegrownFact], *,
                            quota_minimum: int = 8) -> dict[str, object]:
    """One-row homegrown quota verdict for boards."""
    quota_verdict = homegrown_quota_board(facts, quota_minimum=quota_minimum)
    return {"quota_minimum": quota_verdict.quota_minimum,
            "teams": len(quota_verdict.quota_lines),
            "compliant_teams": quota_verdict.quota_compliant_teams,
            "total_shortfall": quota_verdict.quota_total_shortfall,
            "worst_team": (quota_verdict.quota_lines[0].line_team
                           if quota_verdict.quota_lines else None),
            "blockers": list(quota_verdict.quota_blockers)}


def age_transition_summary(facts: Sequence[TransitionFact], *,
                           as_of: str, next_on: str,
                           max_age: int | None = None) -> dict[str, object]:
    """One-row age-band transition verdict for boards."""
    transition_verdict = age_band_transitions(
        facts, as_of=as_of, next_on=next_on, max_age=max_age)
    return {"as_of": transition_verdict.transition_from,
            "next_on": transition_verdict.transition_to,
            "players": len(facts),
            "moved": transition_verdict.transition_moved,
            "ageing_out": list(transition_verdict.transition_ageing_out),
            "entering_senior": transition_verdict.transition_entering_senior,
            "matrix": [{"from_band": from_band, "to_band": to_band,
                        "players": count}
                       for from_band, to_band, count
                       in transition_verdict.transition_matrix],
            "blockers": list(transition_verdict.transition_blockers)}


def registration_risk_summary(
        squads: Sequence[tuple[str, Sequence[str | None]]], *,
        registration_closes_on: str,
        season_ends_on: str) -> dict[str, object]:
    """One-row window-risk summary across named squads.

    Each squad is judged by the same window-risk engine; the
    summary totals expiries before close and before season end
    and names squads carrying either blocker, so a division
    board cannot hide one squad's run-in exposure in an average.
    """
    summary_rows = tuple(
        (squad_name, registration_window_risk(
            squad_expiries, registration_closes_on=registration_closes_on,
            season_ends_on=season_ends_on))
        for squad_name, squad_expiries in squads)
    summary_before_close = sum(row.window_expiring_before_close
                               for _name, row in summary_rows)
    summary_before_end = sum(row.window_expiring_before_end
                             for _name, row in summary_rows)
    summary_blocked = tuple(sorted(
        squad_name for squad_name, row in summary_rows
        if row.window_blockers))
    return {"registration_closes_on": registration_closes_on,
            "season_ends_on": season_ends_on,
            "squads": len(summary_rows),
            "expiring_before_close": summary_before_close,
            "expiring_before_end": summary_before_end,
            "blocked_squads": list(summary_blocked),
            "blockers": [f"squad_window_risk:{name}"
                         for name in summary_blocked]}


def availability_summary(*, squad: int, suspended: int,
                         no_clearance: int,
                         min_available: int = 11) -> dict[str, object]:
    """One-row availability verdict for boards and reports."""
    availability_verdict = availability_depth(
        squad=squad, suspended=suspended, no_clearance=no_clearance,
        min_available=min_available)
    return {"squad": availability_verdict.availability_squad,
            "available": availability_verdict.availability_available,
            "suspended": availability_verdict.availability_suspended,
            "no_clearance": availability_verdict.availability_no_clearance,
            "available_share_basis_points":
                availability_verdict.availability_share_bp,
            "blockers": list(availability_verdict.availability_blockers)}


def pathway_summary(histories: Sequence[tuple[str, int, int]], *,
                    required_years: int = 3,
                    quota_minimum: int = 8) -> dict[str, object]:
    """One-row homegrown pathway forecast for boards."""
    pathway_verdict = homegrown_pathway_forecast(
        histories, required_years=required_years,
        quota_minimum=quota_minimum)
    return {"qualifying_next_season":
                list(pathway_verdict.pathway_qualifying_next),
            "two_years_short": pathway_verdict.pathway_two_years_short,
            "projected_homegrown":
                pathway_verdict.pathway_projected_homegrown,
            "quota_minimum": quota_minimum,
            "blockers": list(pathway_verdict.pathway_blockers)}


def position_depth_summary(
        positions: Sequence[str | None], *,
        minimums: dict[str, int] | None = None) -> dict[str, object]:
    """One-row squad position depth verdict for boards."""
    depth_verdict = squad_position_depth(positions, minimums=minimums)
    return {"players": depth_verdict.depth_total,
            "counts": dict(depth_verdict.depth_counts),
            "thin_groups": list(depth_verdict.depth_thin_groups),
            "blockers": list(depth_verdict.depth_blockers)}


def census_followthrough_summary(repo: Repository, division_id: int, *,
                                 as_of: str,
                                 next_on: str) -> dict[str, object]:
    """One-row census follow-through verdict for boards."""
    census_board = division_census_followthrough(
        repo, division_id, as_of=as_of, next_on=next_on)
    census_profile = census_board["profile"]
    census_transition = census_board["transition"]
    census_expiry = census_board["expiry"]
    return {"division_id": division_id,
            "division": census_board["division"],
            "players": census_board["players"],
            "median_age": (census_profile["median_age"]
                           if isinstance(census_profile, dict) else None),
            "moved": (census_transition["moved"]
                      if isinstance(census_transition, dict) else None),
            "expiring_within_90_days": (
                census_expiry["expiring_within_90_days"]
                if isinstance(census_expiry, dict) else None),
            "blockers": census_board["blockers"]}


def season_expiry_summary(repo: Repository, *, season_id: int,
                          as_of: str) -> dict[str, object]:
    """One-row season registration expiry verdict for boards."""
    season_board = season_registration_expiry(
        repo, season_id=season_id, as_of=as_of)
    return {"season_id": season_id, "season": season_board["season"],
            "as_of": as_of, "total": season_board["total"],
            "expiring_within_90_days":
                season_board["expiring_within_90_days"],
            "earliest_expiry": season_board["earliest_expiry"],
            "teams_at_risk": season_board["teams_at_risk"],
            "blockers": season_board["blockers"]}


def season_homegrown_summary(repo: Repository, *, season_id: int,
                             as_of: str, required_years: int = 3,
                             quota_minimum: int = 8) -> dict[str, object]:
    """One-row season homegrown quota verdict for boards."""
    homegrown_board = season_homegrown_board(
        repo, season_id=season_id, as_of=as_of,
        required_years=required_years, quota_minimum=quota_minimum)
    return {"season_id": season_id, "season": homegrown_board["season"],
            "as_of": as_of, "quota_minimum": quota_minimum,
            "compliant_teams": homegrown_board["compliant_teams"],
            "total_shortfall": homegrown_board["total_shortfall"],
            "blockers": homegrown_board["blockers"]}


def team_depth_summary(repo: Repository, team_id: int, *,
                       season_id: int, as_of: str) -> dict[str, object]:
    """One-row team squad depth verdict for boards."""
    depth_board = team_squad_depth(
        repo, team_id, season_id=season_id, as_of=as_of)
    depth_window = depth_board["window"]
    return {"team_id": team_id, "team": depth_board["team"],
            "season_id": season_id, "as_of": as_of,
            "squad": depth_board["squad"],
            "counts": depth_board["counts"],
            "thin_groups": depth_board["thin_groups"],
            "expiring_before_season_end": (
                depth_window["expiring_before_season_end"]
                if isinstance(depth_window, dict) else None),
            "blockers": depth_board["blockers"]}


def division_transition_summary(repo: Repository, division_id: int, *,
                                as_of: str,
                                next_on: str) -> dict[str, object]:
    """One-row division age-transition verdict for boards."""
    transition_board = division_age_transition(
        repo, division_id, as_of=as_of, next_on=next_on)
    return {"division_id": division_id,
            "division": transition_board["division"],
            "as_of": as_of, "next_on": next_on,
            "players": transition_board["players"],
            "moved": transition_board["moved"],
            "ageing_out": transition_board["ageing_out"],
            "entering_senior": transition_board["entering_senior"],
            "blockers": transition_board["blockers"]}


def division_eligibility_summary(repo: Repository, division_id: int, *,
                                 as_of: str,
                                 next_on: str) -> dict[str, object]:
    """Census, transition and expiry judged for one division."""
    eligibility_board = division_census_followthrough(
        repo, division_id, as_of=as_of, next_on=next_on)
    eligibility_blockers = eligibility_board["blockers"]
    return {"division_id": division_id,
            "division": eligibility_board["division"],
            "as_of": as_of, "next_on": next_on,
            "players": eligibility_board["players"],
            "bands": eligibility_board["bands"],
            "outside_band_count": eligibility_board["outside_band_count"],
            "profile": eligibility_board["profile"],
            "transition": eligibility_board["transition"],
            "expiry": eligibility_board["expiry"],
            "blocker_count": (len(eligibility_blockers)
                              if isinstance(eligibility_blockers, list)
                              else 0),
            "blockers": eligibility_blockers}


def season_eligibility_summary(repo: Repository, *, season_id: int,
                               as_of: str,
                               quota_minimum: int = 8) -> dict[str, object]:
    """Expiry and homegrown compliance judged for one season."""
    season_expiry = season_registration_expiry(
        repo, season_id=season_id, as_of=as_of)
    season_quota = season_homegrown_board(
        repo, season_id=season_id, as_of=as_of,
        quota_minimum=quota_minimum)
    return {"season_id": season_id, "season": season_expiry["season"],
            "as_of": as_of,
            "registrations": season_expiry["total"],
            "expiring_within_90_days":
                season_expiry["expiring_within_90_days"],
            "compliant_teams": season_quota["compliant_teams"],
            "homegrown_shortfall": season_quota["total_shortfall"],
            "blockers": _eligibility_str_list(season_expiry["blockers"])
            + _eligibility_str_list(season_quota["blockers"])}


def _eligibility_str_list(value: object) -> list[str]:
    """String list from a board row, empty for anything else."""
    if isinstance(value, list):
        return [str(item) for item in value]
    return []
