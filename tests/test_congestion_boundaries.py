"""Boundary behaviour of the congestion, tariff and sponsor engines.

Exact edges: caps met exactly, tolerance bands at their limits,
streaks broken by a clear week, recognition on window edges.
"""

from datetime import date

from seasonline.congestion_calendar import (
    competition_mix_lines,
    congestion_risk_lines,
    congestion_streak_lines,
    rest_gap_lines,
    weekly_load_board,
)
from seasonline.cup_planning import CupFixtureSlot
from seasonline.officials_double import DutySlot, double_duty_lines
from seasonline.sponsor_recognition import (
    OpenBalance,
    ageing_concentration,
    arrears_ageing_by_fee_type,
    sponsor_recognition,
)
from seasonline.tariff_consistency import (
    DecidedSanction,
    appeal_deviation_lines,
    division_tariff_lines,
    offence_consistency_lines,
)


def _slot(team: int, competition: str, day: int) -> CupFixtureSlot:
    return CupFixtureSlot(slot_team_id=team, slot_competition=competition,
                          slot_on=date(2026, 9, day))


def test_weekly_cap_edges() -> None:
    slots = tuple(_slot(1, "Premier", day) for day in (7, 9, 11, 13))
    assert weekly_load_board(slots, max_per_week=4)[0].load_verdict == "at_cap"
    assert weekly_load_board(slots, max_per_week=3)[0].load_verdict == "overloaded"
    single = weekly_load_board((_slot(1, "Premier", 7),), max_per_week=1)
    assert single[0].load_verdict == "at_cap"
    busy = weekly_load_board((_slot(1, "Premier", 7), _slot(1, "Cup", 8)), max_per_week=3)
    assert busy[0].load_verdict == "busy"


def test_risk_score_threshold_edges() -> None:
    # One cross breach (3) + shortfall 1 = 4: watch, not postpone.
    watch = congestion_risk_lines((_slot(1, "Premier", 7), _slot(1, "Cup", 9)))
    assert (watch[0].risk_score, watch[0].risk_verdict) == (4, "watch")
    # Same-day cross breach: 3 + shortfall 3 = 6, still watch alone.
    same_day = congestion_risk_lines((_slot(1, "Premier", 7), _slot(1, "Cup", 7)))
    assert (same_day[0].risk_score, same_day[0].risk_verdict) == (6, "watch")
    calm = congestion_risk_lines((_slot(1, "Premier", 7), _slot(1, "Premier", 14)))
    assert calm[0].risk_verdict == "clear"


def test_streak_broken_by_clear_week() -> None:
    slots = (_slot(1, "Premier", 7), _slot(1, "Cup", 9),
        _slot(1, "Premier", 14), _slot(1, "Cup", 16), _slot(1, "Premier", 28), _slot(1, "Cup", 30),
    )
    line = congestion_streak_lines(slots)[0]
    assert (line.streak_longest_loaded_weeks, line.streak_loaded_weeks,
            line.streak_verdict) == (2, 3, "watch")


def test_mix_and_gap_edges() -> None:
    league_only = competition_mix_lines((_slot(1, "Premier", 7),))
    assert league_only[0].mix_verdict == "league_only"
    assert league_only[0].mix_league_basis_points == 10_000
    gaps = rest_gap_lines((_slot(1, "Premier", 7), _slot(1, "Premier", 10)))
    assert (gaps[0].gap_three_plus, gaps[0].gap_verdict) == (1, "clear")
    tight = rest_gap_lines((_slot(1, "Premier", 7), _slot(1, "Premier", 9)), min_rest_days=2)
    assert tight[0].gap_verdict == "tight"


def test_double_duty_edges() -> None:
    duties = (DutySlot(1, "Premier", date(2026, 9, 12), "referee"),
        DutySlot(1, "Premier", date(2026, 9, 12), "assistant-1"),)
    line = double_duty_lines(duties)[0]
    assert (line.double_same_day, line.double_cross_competition_days,
            line.double_verdict) == (1, 0, "stretched")


def _case(case_id: int, division: str, fine: int) -> DecidedSanction:
    return DecidedSanction(decided_case_id=case_id, decided_offence="dissent",
        decided_division=division, decided_fine_cents=fine,
        decided_matches_banned=1, decided_points_deducted=0)


def test_tariff_tolerance_edges() -> None:
    # Spread exactly at tolerance: consistent (verdict needs >).
    cases = (_case(1, "Premier", 2_500), _case(2, "Championship", 3_125))
    line = offence_consistency_lines(cases, spread_tolerance_bp=2_500)[0]
    assert (line.consistency_fine_spread_basis_points,
            line.consistency_verdict) == (2_500, "consistent")
    over = offence_consistency_lines((_case(1, "Premier", 2_500), _case(2, "Championship", 3_126)),
        spread_tolerance_bp=2_500)[0]
    assert over.consistency_verdict == "inconsistent"
    division = division_tariff_lines((_case(1, "Premier", 3_125),))[0]
    assert division.division_verdict == "aligned"
    harsh = division_tariff_lines((_case(1, "Premier", 3_126),))[0]
    assert harsh.division_verdict == "harsh"


def test_appeal_band_edges() -> None:
    cases = (_case(1, "Premier", 5_000),)
    corrected = appeal_deviation_lines(cases, ((1, "upheld", 3_125),))[0]
    assert (corrected.deviation_after_basis_points,
            corrected.deviation_verdict) == (12_500, "corrected")
    deviant = appeal_deviation_lines(cases, ((1, "upheld", 3_126),))[0]
    assert deviant.deviation_verdict == "still_deviant"


def test_recognition_window_edges() -> None:
    window = {"starts_on": "2026-09-01", "ends_on": "2026-09-30"}
    first = sponsor_recognition(30_000, 1_000, 1_000, as_of="2026-09-01", **window)
    assert (first.recognition_elapsed_days, first.recognition_recognised_cents) == (1, 1_000)
    last = sponsor_recognition(30_000, 30_000, 30_000, as_of="2026-09-30", **window)
    assert last.recognition_recognised_cents == 30_000
    assert last.recognition_verdict == "on_track"


def test_ageing_concentration_edges() -> None:
    balances = (OpenBalance("sponsor", date(2026, 12, 1), 25_000),
        OpenBalance("team_fee", date(2026, 12, 1), 25_000),
        OpenBalance("player_fee", date(2026, 12, 1), 25_000),
        OpenBalance("official_fee", date(2026, 12, 1), 25_000),)
    lines = arrears_ageing_by_fee_type(balances, as_of="2026-11-14")
    concentration = ageing_concentration(lines)
    assert (concentration.concentration_worst_basis_points,
            concentration.concentration_verdict) == (2_500, "spread")
    assert all(row.ageing_verdict == "clear" for row in lines)


def test_summary_and_forecast_boundaries() -> None:
    from seasonline.congestion_calendar import congestion_summary
    from seasonline.officials_double import duty_summary
    from seasonline.sponsor_recognition import (
        instalment_alignment,
        sponsor_cash_forecast,
    )
    from seasonline.tariff_consistency import tariff_summary

    stretched = congestion_summary((_slot(1, "Premier", 7), _slot(1, "Cup", 9)))
    assert stretched.summary_verdict == "stretched"
    duty = duty_summary((DutySlot(1, "Premier", date(2026, 9, 12)),))
    assert (duty.dutysummary_verdict, duty.dutysummary_worst_official_id) == ("clear", 1)
    skewed = tariff_summary((_case(1, "Premier", 5_000),))
    assert skewed.tariffsummary_verdict == "skewed"
    aligned = instalment_alignment(30_000, (30_000,), ("2026-09-30",),
        starts_on="2026-09-01", ends_on="2026-09-30")
    assert aligned[0].alignment_verdict == "aligned"
    forecast = sponsor_cash_forecast((("Acme", 30_000, 30_000, "2026-09-01", "2026-09-30", 1),),
        as_of="2026-09-15", horizon_months=3)
    assert [row.forecast_due_cents for row in forecast] == [0, 0, 0]
    assert forecast[-1].forecast_month_start == date(2026, 11, 1)


def test_venue_and_party_boundaries() -> None:
    from seasonline.congestion_calendar import venue_clash_lines
    from seasonline.sponsor_recognition import (
        PartyBalance,
        arrears_ageing_by_party,
    )

    venue = venue_clash_lines((("Arena", "Premier", date(2026, 9, 7)),), max_per_week=1)
    assert venue[0].venue_verdict == "clear"
    party = arrears_ageing_by_party((PartyBalance("Acme", "sponsor", date(2026, 11, 14), 100),),
        as_of="2026-11-14")
    assert (party[0].partyageing_oldest_days, party[0].partyageing_verdict) == (0, "clear")
    critical = arrears_ageing_by_party((PartyBalance("Acme", "sponsor", date(2026, 8, 15), 100),),
        as_of="2026-11-14")
    assert critical[0].partyageing_oldest_days == 91
    assert critical[0].partyageing_verdict == "critical"


def test_span_renewal_severity_boundaries() -> None:
    from seasonline.congestion_calendar import club_span_lines
    from seasonline.sponsor_recognition import renewal_risk_lines
    from seasonline.tariff_consistency import division_severity_lines

    span_balanced = club_span_lines((_slot(3, "Premier", 7),
        _slot(3, "Premier", 20)))
    assert (span_balanced[0].span_days, span_balanced[0].span_density_basis_points,
            span_balanced[0].span_verdict) == (14, 3_333, "balanced")
    renewal_today = renewal_risk_lines(
        (("Acme", 10_000, 10_000, "2026-11-14"),), as_of="2026-11-14")
    assert (renewal_today[0].renewal_days_left, renewal_today[0].renewal_verdict) == (0, "settled")
    renewal_edge = renewal_risk_lines((("Beta", 10_000, 4_999, "2026-12-14"),), as_of="2026-11-14")
    assert (renewal_edge[0].renewal_days_left, renewal_edge[0].renewal_unpaid_basis_points,
            renewal_edge[0].renewal_verdict) == (30, 5_001, "at_risk")
    renewal_outside = renewal_risk_lines((("Gamma", 10_000, 0, "2027-01-14"),), as_of="2026-11-14")
    assert renewal_outside == ()
    severity_edge = division_severity_lines((DecidedSanction(
        decided_case_id=21, decided_offence="dissent",
        decided_division="Premier", decided_fine_cents=2_500,
        decided_matches_banned=4, decided_points_deducted=0),))
    assert (severity_edge[0].severity_index, severity_edge[0].severity_verdict) == (50, "heavy")


def test_weekday_and_offence_severity_boundaries() -> None:
    from seasonline.congestion_calendar import weekday_load_lines
    from seasonline.tariff_consistency import offence_severity_lines

    weekday_peak = weekday_load_lines((_slot(4, "Premier", 5), _slot(5, "Premier", 5),
        _slot(6, "Cup", 5)))
    assert [(weekday_row.weekday_name, weekday_row.weekday_fixtures, weekday_row.weekday_clubs,
             weekday_row.weekday_share_basis_points, weekday_row.weekday_verdict) for weekday_row in
            weekday_peak] == [("Saturday", 3, 3, 10_000, "peak")]
    weekday_quiet = weekday_load_lines(tuple(_slot(weekday_team, "Premier", 5 + weekday_team % 2)
        for weekday_team in range(1, 21)))
    assert weekday_quiet[0].weekday_verdict == "peak"
    offencesev_soft = offence_severity_lines((_case(31, "Premier", 1_000),))
    assert (offencesev_soft[0].offencesev_mean_deviation_basis_points,
            offencesev_soft[0].offencesev_verdict) == (4_000, "softening")
    offencesev_edge = offence_severity_lines((_case(32, "Premier", 3_125),))
    assert (offencesev_edge[0].offencesev_mean_deviation_basis_points,
            offencesev_edge[0].offencesev_verdict) == (12_500, "steady")


def test_month_and_coverage_boundaries() -> None:
    from seasonline.congestion_calendar import month_load_lines
    from seasonline.sponsor_recognition import package_coverage_lines

    monthload_slots = [_slot(monthload_team, "Premier", 5)
                       for monthload_team in range(1, 11)]
    monthload_slots.append(_slot(11, "Cup", 5))
    monthload_quiet = month_load_lines(monthload_slots)
    assert monthload_quiet[0].monthload_verdict == "peak"
    coverage_edge = package_coverage_lines(
        (("Acme", 10_000, 5_000, 2_500),))
    assert (coverage_edge[0].coverage_invoiced_basis_points,
            coverage_edge[0].coverage_paid_basis_points,
            coverage_edge[0].coverage_verdict) == (
        5_000, 2_500, "progressing")
    coverage_cash = package_coverage_lines(
        (("Beta", 10_000, 5_001, 2_500),))
    assert coverage_cash[0].coverage_verdict == "cash_lagging"
