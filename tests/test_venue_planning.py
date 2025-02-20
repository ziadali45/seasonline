"""Exact tests for pitch rotation, booking prices, maintenance, capacity, hours."""
from datetime import date, datetime, time

import pytest

from seasonline import venue_planning as vp
from tests.factories import assert_refusals


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 9, day, hour, minute)  # 2026-09-05 is a Saturday
def test_rotation_longest_first_balances_wear_under_cap() -> None:
    pitches = (vp.PitchState(1, 300, 2), vp.PitchState(2, 0, 0), vp.PitchState(3, 150, 1))
    rotation_plan = vp.assign_fixtures_to_pitches(pitches, (90, 90, 60, 120), 3)
    assert rotation_plan.assignments == ((0, 2), (1, 3), (2, 2), (3, 2))
    assert rotation_plan.resulting_wear == ((1, 300), (2, 270), (3, 240))
    assert rotation_plan.matches_after == ((1, 2), (2, 3), (3, 2))
    assert rotation_plan.wear_imbalance_minutes == 60
def test_rotation_ties_pick_lowest_pitch_id_regardless_of_input_order() -> None:
    tied = (vp.PitchState(2, 100, 0), vp.PitchState(1, 100, 0))
    rotation_plan = vp.assign_fixtures_to_pitches(tied, (60, 30), 2)
    assert rotation_plan.assignments == ((0, 1), (1, 2))
    assert (rotation_plan.resulting_wear,
            rotation_plan.wear_imbalance_minutes) == (((1, 160), (2, 130)), 30)
def test_rotation_cap_forces_fixture_onto_worn_pitch() -> None:
    capped = (vp.PitchState(1, 0, 2), vp.PitchState(2, 500, 0))
    rotation_plan = vp.assign_fixtures_to_pitches(capped, (90,), 2)
    assert rotation_plan.assignments == ((0, 2),)
    assert rotation_plan.resulting_wear == ((1, 0), (2, 590))
def test_rotation_with_no_fixtures_reports_prior_wear_spread() -> None:
    plan = vp.assign_fixtures_to_pitches((vp.PitchState(1, 120, 1), vp.PitchState(2, 45, 0)), (), 3)
    assert plan.assignments == ()
    assert (plan.matches_after, plan.wear_imbalance_minutes) == (((1, 1), (2, 0)), 75)
def test_rotation_single_pitch_absorbs_every_fixture() -> None:
    solo = vp.assign_fixtures_to_pitches((vp.PitchState(7, 10, 0),), (30, 45), 2)
    assert solo.assignments == ((0, 7), (1, 7))
    assert solo.resulting_wear == ((7, 85),)
    assert solo.wear_imbalance_minutes == 0
@pytest.mark.parametrize("proposed,matches,cap,minutes,threshold,heavy_on,rest,expected", [
    (9, 1, 3, 100, 300, 7, 2, (True, "available", 9, 2, False)),
    (9, 2, 3, 300, 300, 7, 2, (False, "resting_after_heavy_use", 10, 1, True)),
    (10, 2, 3, 300, 300, 7, 2, (True, "available", 10, 1, True)),
    (13, 3, 3, 100, 300, None, 2, (False, "weekly_cap_reached", 14, 0, False)),
    (7, 2, 2, 0, 300, None, 0, (False, "weekly_cap_reached", 14, 0, False)),
    (11, 3, 3, 400, 300, 10, 1, (False, "weekly_cap_reached", 14, 0, True)),
    (11, 3, 3, 400, 300, 11, 5, (False, "resting_after_heavy_use", 17, 0, True)),
    (8, 1, 4, 500, 300, 7, 0, (True, "available", 8, 3, True)),
    (7, 0, 3, 500, 300, 7, 1, (False, "resting_after_heavy_use", 9, 3, True)),
    (12, 2, 5, 299, 300, 11, 3, (True, "available", 12, 3, False)),])
def test_pitch_rest_status_boundaries(proposed, matches, cap, minutes, threshold,
                                      heavy_on, rest, expected) -> None:
    pitch_verdict = vp.pitch_rest_status(date(2026, 9, proposed), matches, cap, minutes, threshold,
                                None if heavy_on is None else date(2026, 9, heavy_on), rest)
    assert (pitch_verdict.allowed, pitch_verdict.reason, pitch_verdict.earliest_on.day,
            pitch_verdict.matches_remaining, pitch_verdict.heavy_week) == expected
@pytest.mark.parametrize("start,minutes,pitches,base,peak,flood,lights,expected", [
    (at(7, 15), 60, 1, 4000, 8000, 0, False, (0, 4, 4000, 0, 0, 0, 4000)),
    (at(7, 16, 30), 60, 1, 4000, 8000, 0, False, (2, 2, 6000, 0, 0, 0, 6000)),
    (at(11, 21, 30), 60, 1, 4000, 8000, 0, False, (2, 2, 6000, 0, 0, 0, 6000)),
    (at(12, 8, 30), 60, 1, 4000, 8000, 0, False, (2, 2, 6000, 0, 0, 0, 6000)),
    (at(12, 17, 30), 60, 1, 4000, 8000, 0, False, (2, 2, 6000, 0, 0, 0, 6000)),
    (at(13, 10), 90, 2, 4000, 8000, 0, False, (6, 0, 24000, 0, 500, 1200, 22800)),
    (at(8, 10), 45, 3, 4000, 8000, 0, False, (0, 3, 9000, 0, 1000, 900, 8100)),
    (at(9, 18), 60, 1, 4000, 8000, 2000, True, (4, 0, 8000, 2000, 0, 0, 10000)),
    (at(9, 16), 120, 1, 4000, 8000, 2000, True, (4, 4, 12000, 2000, 0, 0, 14000)),
    (at(10, 6), 60, 1, 4000, 8000, 2000, True, (0, 4, 4000, 2000, 0, 0, 6000)),
    (at(10, 10), 60, 1, 4000, 8000, 2000, True, (0, 4, 4000, 0, 0, 0, 4000)),
    (at(7, 10), 15, 2, 3332, 3332, 0, False, (0, 1, 1666, 0, 500, 83, 1583)),
    (at(7, 10), 15, 4, 4000, 4000, 0, False, (0, 1, 4000, 0, 1000, 400, 3600)),
    (at(11, 23, 30), 60, 1, 4000, 8000, 2000, True, (0, 4, 4000, 2000, 0, 0, 6000)),
    (at(8, 12), 60, 1, 0, 0, 0, False, (0, 4, 0, 0, 0, 0, 0)),
    (at(12, 9), 15, 3, 4000, 8000, 2000, True, (1, 0, 6000, 0, 1000, 600, 5400)),])
def test_booking_price_peak_floodlight_and_discount(start, minutes, pitches, base, peak,
                                                    flood, lights, expected) -> None:
    price = vp.booking_price(start, minutes, pitches, base, peak, flood,
                          floodlights_requested=lights, floodlights_available=lights)
    assert (price.peak_blocks, price.off_peak_blocks, price.pitch_subtotal_cents,
            price.floodlight_cents, price.discount_basis_points, price.discount_cents,
            price.total_cents) == expected

BUSY = (vp.BusyWindow(at(12, 15), at(12, 17), "fixture A"),
        vp.BusyWindow(at(12, 10), at(12, 11, 30), "booking B"),
        vp.BusyWindow(at(12, 18), at(12, 19), "training C"))
@pytest.mark.parametrize("start,minutes,labels", [
    (at(12, 11, 30), 210, ()),
    (at(12, 11), 60, ("booking B",)),
    (at(12, 14), 240, ("fixture A",)),
    (at(12, 10, 30), 480, ("booking B", "fixture A", "training C")),
    (at(12, 19), 60, ()),
    (at(12, 9), 60, ()),
    (at(12, 16, 59), 1, ("fixture A",)),])
def test_maintenance_conflicts_half_open(start, minutes, labels) -> None:
    assert vp.maintenance_conflicts(start, minutes, BUSY) == labels
def test_maintenance_conflicts_order_same_start_by_label() -> None:
    twins = (vp.BusyWindow(at(12, 10), at(12, 12), "z"), vp.BusyWindow(at(12, 10), at(12, 11), "a"))
    assert vp.maintenance_conflicts(at(12, 10, 30), 30, twins) == ("a", "z")
    assert vp.maintenance_conflicts(at(12, 10, 30), 30, ()) == ()
@pytest.mark.parametrize("search_from,search_until,minutes,busy,earliest", [
    (at(12, 6), at(13, 22), 120, BUSY, at(12, 8)),
    (at(12, 14), at(13, 22), 120, BUSY, at(12, 19)),
    (at(12, 20, 30), at(14, 22), 120, (), at(13, 8)),
    (at(12, 20), at(12, 22), 120, (), at(12, 20)),
    (at(12, 8), at(13, 22), 60,
     (vp.BusyWindow(at(12, 8), at(12, 12), "reseeding"),
      vp.BusyWindow(at(12, 12), at(12, 13), "line marking")), at(12, 13)),
    (at(12, 7), at(12, 22), 60, (vp.BusyWindow(at(12, 8), at(12, 9), "school final"),), at(12, 9)),
    (at(12, 7), at(14, 22), 90, (vp.BusyWindow(at(12, 8), at(13, 10), "tournament"),), at(13, 10)),
    (at(12, 21), at(13, 22), 60, (), at(12, 21)),
    (at(12, 12), at(12, 13), 60, (), at(12, 12)),])
def test_earliest_maintenance_window(search_from, search_until, minutes, busy, earliest) -> None:
    found = vp.earliest_maintenance_window(search_from, search_until, minutes, busy,
                                        time(8), time(22))
    assert found == earliest
@pytest.mark.parametrize("capacity,safety,standing,buffer_bp,away,expected", [
    (10000, 9000, 2500, 500, 1000, (9000, 2250, 6750, 450, 8550, 7695, 855)),
    (999, 10000, 3333, 0, 3333, (999, 332, 667, 0, 999, 667, 332)),
    (5000, 8000, 0, 1000, 0, (4000, 0, 4000, 400, 3600, 3600, 0)),
    (2000, 5000, 10000, 9999, 10000, (1000, 1000, 0, 999, 1, 0, 1)),
    (12345, 8765, 1234, 234, 3456, (10820, 1335, 9485, 253, 10567, 6916, 3651)),])
def test_segregation_split_exact_accounting(capacity, safety, standing, buffer_bp,
                                            away, expected) -> None:
    split = vp.segregation_split(capacity, safety, standing, buffer_bp, away)
    assert (split.safe_capacity, split.standing_places, split.seated_places,
            split.buffer_places, split.sellable_places, split.home_places,
            split.away_places) == expected
    assert split.home_places + split.away_places + split.buffer_places == split.safe_capacity
def test_check_attendance_headroom_at_and_below_cap() -> None:
    split = vp.segregation_split(10000, 9000, 2500, 500, 1000)
    assert vp.check_attendance(8550, split) == 0
    assert vp.check_attendance(8000, split) == 550
    assert vp.check_attendance(0, split) == 8550
@pytest.mark.parametrize("kickoff,match,before,after,lights,expected", [
    (at(12, 15), 90, 30, 15, True, (True, 0, 0, False, False)),
    (at(12, 8, 30), 90, 30, 0, False, (True, 0, 0, False, False)),
    (at(12, 20), 90, 15, 30, True, (True, 0, 0, True, False)),
    (at(12, 20), 105, 0, 15, False, (True, 0, 0, True, True)),
    (at(12, 8, 15), 90, 30, 15, True, (False, 15, 0, False, False)),
    (at(12, 20, 30), 90, 10, 30, False, (False, 0, 30, True, True)),
    (at(12, 18), 90, 20, 0, False, (True, 0, 0, False, False)),
    (at(12, 18, 1), 90, 20, 0, False, (True, 0, 0, True, True)),
    (at(12, 23), 90, 30, 30, True, (False, 0, 180, True, False)),
    (at(12, 7), 60, 0, 0, True, (False, 60, 0, False, False)),])
def test_fixture_window_verdict_hours_and_dusk(kickoff, match, before, after,
                                               lights, expected) -> None:
    fixture_verdict = vp.fixture_window_verdict(kickoff, match, before, after,
                                     time(8), time(22), time(19, 30), lights)
    assert (fixture_verdict.within_opening_hours, fixture_verdict.minutes_before_open,
            fixture_verdict.minutes_after_close, fixture_verdict.needs_floodlights,
            fixture_verdict.floodlight_shortfall) == expected
def test_fixture_window_occupancy_moments_include_turnaround() -> None:
    fixture_verdict = vp.fixture_window_verdict(at(12, 15), 90, 45, 25,
                                        time(8), time(22), time(19, 30), True)
    assert fixture_verdict.occupied_from == at(12, 14, 15)
    assert fixture_verdict.occupied_until == at(12, 16, 55)

AP, RS = vp.assign_fixtures_to_pitches, vp.pitch_rest_status
BP, MC = vp.booking_price, vp.maintenance_conflicts
EM, SS = vp.earliest_maintenance_window, vp.segregation_split
CA, WV = vp.check_attendance, vp.fixture_window_verdict
PS, BW, SEP9 = vp.PitchState, vp.BusyWindow, date(2026, 9, 9)
ONE_PITCH = (PS(1, 0, 0),)
SPLIT = SS(1000, 10000, 0, 0, 0)
def test_venue_planning_refusals() -> None:
    assert_refusals([(lambda: AP(ONE_PITCH, (), 0), "invalid_weekly_cap"),
    (lambda: AP((), (60,), 2), "no_pitches"),
    (lambda: AP((PS(1, 0, 0), PS(1, 5, 0)), (), 2), "duplicate_pitch_id"),
    (lambda: AP((PS(0, 0, 0),), (), 2), "invalid_pitch_id"),
    (lambda: AP((PS(1, -1, 0),), (), 2), "negative_pitch_wear"),
    (lambda: AP((PS(1, 0, -1),), (), 2), "negative_week_matches"),
    (lambda: AP((PS(1, 0, 3),), (), 2), "pitch_over_weekly_cap"),
    (lambda: AP(ONE_PITCH, (0,), 2), "invalid_fixture_minutes"),
    (lambda: AP((PS(1, 0, 1),), (60, 60), 2), "insufficient_pitch_slots"),
    (lambda: RS(SEP9, 0, 3, 0, 300, None, -1), "invalid_rest_days"),
    (lambda: RS(SEP9, 0, 3, 0, 0, None, 1), "invalid_heavy_threshold"),
    (lambda: RS(SEP9, 0, 3, -5, 300, None, 1), "negative_week_minutes"),
    (lambda: RS(SEP9, -1, 3, 0, 300, None, 1), "negative_rest_matches"),
    (lambda: RS(SEP9, 0, 0, 0, 300, None, 1), "rest_cap_not_positive"),
    (lambda: RS(SEP9, 3, 2, 0, 300, None, 1), "matches_over_weekly_cap"),
    (lambda: RS(SEP9, 0, 3, 0, 300, date(2026, 9, 10), 1), "proposed_before_heavy_use"),
    (lambda: RS(SEP9, 0, 3, 400, 300, None, 1), "heavy_use_without_date"),
    (lambda: BP(at(7, 10), 20, 1, 4000, 8000), "invalid_booking_minutes"),
    (lambda: BP(at(7, 10), 60, 33, 4000, 8000), "invalid_pitch_count"),
    (lambda: BP(at(7, 10), 60, 1, -4000, 8000), "negative_booking_rate"),
    (lambda: BP(at(7, 10), 60, 1, 8000, 4000), "peak_rate_below_base"),
    (lambda: BP(at(7, 10), 60, 1, 4000, 8000, -2000), "negative_floodlight_rate"),
    (lambda: BP(at(7, 10), 60, 1, 4001, 8000), "hourly_rate_not_quarter_exact"),
    (lambda: BP(at(7, 19), 60, 1, 4000, 8000, 2000, floodlights_requested=True),
     "floodlights_unavailable"),
    (lambda: MC(at(12, 12), 0, ()), "invalid_maintenance_duration"),
    (lambda: MC(at(12, 12), 60, (BW(at(12, 13), at(12, 13), "x"),)), "invalid_busy_window"),
    (lambda: MC(at(12, 12), 60, (BW(at(12, 13), at(12, 14), " "),)), "blank_busy_label"),
    (lambda: EM(at(12, 8), at(13, 22), 0, (), time(8), time(22)), "invalid_maintenance_span"),
    (lambda: EM(at(12, 8), at(13, 22), 60, (), time(22), time(8)), "invalid_opening_hours"),
    (lambda: EM(at(13, 8), at(12, 22), 60, (), time(8), time(22)), "search_window_inverted"),
    (lambda: EM(at(12, 8), at(15, 22), 900, (), time(8), time(22)), "no_maintenance_window"),
    (lambda: SS(0, 9000, 0, 0, 0), "invalid_capacity"),
    (lambda: SS(1000, 0, 0, 0, 0), "invalid_safety_ratio"),
    (lambda: SS(1000, 9000, 10001, 0, 0), "invalid_standing_ratio"),
    (lambda: SS(1000, 9000, 0, 10000, 0), "invalid_buffer_ratio"),
    (lambda: SS(1000, 9000, 0, 0, -1), "invalid_away_share"),
    (lambda: SS(10, 100, 0, 0, 0), "safe_capacity_zero"),
    (lambda: CA(-1, SPLIT), "negative_expected_attendance"),
    (lambda: CA(1001, SPLIT), "attendance_over_cap"),
    (lambda: WV(at(12, 15), 0, 0, 0, time(8), time(22), time(19), True), "invalid_match_minutes"),
    (lambda: WV(at(12, 15), 90, -1, 0, time(8), time(22), time(19), True), "invalid_turnaround"),
    (lambda: WV(at(12, 15), 90, 0, 0, time(22), time(8), time(19), True), "venue_hours_inverted"),])
