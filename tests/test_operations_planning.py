"""Exact tests for award judging, kit lifecycle, incidents and campaigns."""

from datetime import datetime as dt
from datetime import timezone

import pytest

from seasonline.errors import InputError
from seasonline.operations_planning import (
    allocate_kit,
    deduplicate_audience,
    incident_escalation,
    kit_book_value_cents,
    kit_replacement_forecast,
    rank_award,
    reminder_cadence,
    send_window_plan,
    shortlist_cut,
    weighted_total_bp,
)
from tests.factories import refused

UTC = timezone.utc
W = {"craft": 6000, "impact": 4000}
FIXTURE = dt(2026, 9, 5, 18, tzinfo=UTC)

@pytest.mark.parametrize(("scores", "weights", "expected"), [
    ({"craft": 8000, "impact": 5000}, W, 6800), ({"craft": 10000, "impact": 10000}, W, 10000),
    ({"craft": 0, "impact": 0}, W, 0), ({"a": 9999, "b": 0}, {"a": 1, "b": 9999}, 0),
    ({"a": 9999, "b": 10000}, {"a": 5000, "b": 5000}, 9999)])
def test_weighted_total_exact_basis_points(scores, weights, expected):
    assert weighted_total_bp(scores, weights) == expected

def test_rank_award_excludes_conflicts_and_shares_tied_rank():
    ballots = [("j1", "ana", {"craft": 9000, "impact": 8000}),
               ("j2", "ana", {"craft": 7000, "impact": 9000}),
               ("j3", "ana", {"craft": 10000, "impact": 10000}),
               ("j1", "bo", {"craft": 8000, "impact": 8500}),
               ("j2", "bo", {"craft": 8200, "impact": 8200}),
               ("j1", "cy", {"craft": 6000, "impact": 6000}),
               ("j1", "di", {"craft": 5000, "impact": 5000}),
               ("j2", "di", {"craft": 4000, "impact": 6000})]
    ranked = rank_award(ballots, W, conflicts=[("j3", "ana")])
    assert [(r.nominee_id, r.total_basis_points, r.counted_ballots,
             r.excluded_ballots, r.rank, r.tied) for r in ranked] == [
        ("ana", 8200, 2, 1, 1, True), ("bo", 8200, 2, 0, 1, True),
        ("cy", 6000, 1, 0, 3, False), ("di", 4900, 2, 0, 4, False)]
    mean_floor = rank_award([("j1", "ana", {"only": 8001}), ("j2", "ana", {"only": 8000})],
                            {"only": 10000})
    assert mean_floor[0].total_basis_points == 8000

SCORED = [("ana", 8200), ("bo", 8200), ("cy", 7000), ("di", 7000), ("ed", 1000)]

def test_shortlist_cut_extends_over_ties_at_the_cut():
    assert shortlist_cut(SCORED, 1) == (("ana", 8200, 1), ("bo", 8200, 1))
    assert shortlist_cut(SCORED, 3) == (("ana", 8200, 1), ("bo", 8200, 1),
                                        ("cy", 7000, 3), ("di", 7000, 3))
    assert shortlist_cut(SCORED, 9)[-1] == ("ed", 1000, 5)
    assert len(shortlist_cut(SCORED, 2)) == 2

@pytest.mark.parametrize(("cost", "salvage", "life", "used", "expected"), [
    (10001, 1, 3, 0, 10001), (10001, 1, 3, 1, 6668), (10001, 1, 3, 2, 3335),
    (10001, 1, 3, 3, 1), (10001, 1, 3, 9, 1), (12000, 0, 4, 1, 9000),
    (9999, 9999, 5, 2, 9999), (5000, 500, 1, 1, 500)])
def test_kit_book_value_straight_line(cost, salvage, life, used, expected):
    assert kit_book_value_cents(cost, salvage, life, used) == expected

def test_kit_replacement_forecast_bands_and_order():
    items = [("boots", 4, 5, 90), ("shirts", 0, 4, 100), ("balls", 2, 6, 25),
             ("bibs", 1, 3, 0), ("cones", 0, 10, 76), ("nets", 3, 3, 80),
             ("flags", 0, 9, 51), ("poles", 0, 9, 50)]
    forecast = kit_replacement_forecast(items)
    assert [(f.item_id, f.seasons_until_replacement, f.urgency) for f in forecast] == [
        ("bibs", 0, "immediate"), ("nets", 0, "immediate"), ("balls", 1, "next_season"),
        ("boots", 1, "next_season"), ("poles", 2, "plan"), ("flags", 3, "monitor"),
        ("cones", 4, "monitor"), ("shirts", 4, "monitor")]
    assert kit_replacement_forecast([]) == ()

def test_allocate_kit_largest_remainder_with_reserve():
    plan = allocate_kit(10, {"alpha": 5, "beta": 3, "gamma": 2}, reserve_units=1)
    assert plan.allocations == (("alpha", 5, 4), ("beta", 3, 3), ("gamma", 2, 2))
    assert (plan.reserve_held, plan.unallocated) == (1, 0)

def test_allocate_kit_surplus_and_remainder_tie_breaks():
    surplus = allocate_kit(20, {"alpha": 5, "beta": 3}, reserve_units=2)
    assert (surplus.allocations, surplus.unallocated) == ((("alpha", 5, 5), ("beta", 3, 3)), 10)
    assert [u for _, _, u in allocate_kit(5, {"a": 3, "b": 3, "c": 4}).allocations] == [2, 1, 2]
    assert allocate_kit(2, {"a": 1, "b": 3}).allocations == (("a", 1, 0), ("b", 3, 2))
    assert allocate_kit(4, {"a": 0, "b": 4}).allocations == (("a", 0, 0), ("b", 4, 4))

@pytest.mark.parametrize(("severity", "priors", "vulnerable", "level", "deadline", "review"), [
    (1, 0, False, 1, 72, False), (2, 0, False, 2, 48, False), (3, 0, False, 3, 24, False),
    (2, 1, False, 3, 24, False), (2, 2, False, 4, 8, True), (1, 3, False, 3, 24, True),
    (1, 4, False, 4, 8, True), (5, 4, True, 5, 2, True), (4, 0, True, 5, 2, True),
    (1, 0, True, 2, 48, False)])
def test_incident_escalation_matrix(severity, priors, vulnerable, level, deadline, review):
    result = incident_escalation(severity, priors, vulnerable_involved=vulnerable)
    assert (result.level, result.response_deadline_hours, result.review_required) == \
        (level, deadline, review)

def test_incident_notify_lists():
    assert incident_escalation(1, 0).notify == ("duty_officer",)
    assert incident_escalation(1, 0, vulnerable_involved=True).notify == \
        ("duty_officer", "team_lead")
    assert incident_escalation(2, 0, vulnerable_involved=True).notify == (
        "duty_officer", "team_lead", "league_secretary", "safeguarding_lead")
    top = incident_escalation(5, 0).notify
    assert (len(top), top[-1]) == (5, "league_chair")

def test_deduplicate_audience_first_segment_wins():
    plan = deduplicate_audience({"players": ["ana", "bo", "cy"], "parents": ["bo", "di", "ana"],
                                 "coaches": ["ed", "di"]})
    assert plan.members == (("ana", "players"), ("bo", "players"), ("cy", "players"),
                            ("di", "parents"), ("ed", "coaches"))
    assert (plan.duplicates_removed, plan.kept_by_segment) == \
        (3, (("players", 3), ("parents", 1), ("coaches", 1)))
    within = deduplicate_audience({"a": ["x", "x", "y"], "b": []})
    assert (within.members, within.duplicates_removed, within.kept_by_segment) == \
        ((("x", "a"), ("y", "a")), 1, (("a", 2), ("b", 0)))

def test_send_window_spacing_pushes_out_of_quiet_hours():
    plan = send_window_plan(dt(2026, 9, 1, 20, tzinfo=UTC), 3, min_gap_hours=4)
    assert plan == (dt(2026, 9, 1, 20, tzinfo=UTC), dt(2026, 9, 2, 7, tzinfo=UTC),
                    dt(2026, 9, 2, 11, tzinfo=UTC))

def test_send_window_quiet_boundaries():
    evening = send_window_plan(dt(2026, 9, 1, 23, 30, tzinfo=UTC), 1, min_gap_hours=4)
    assert evening == (dt(2026, 9, 2, 7, tzinfo=UTC),)
    morning = send_window_plan(dt(2026, 9, 1, 3, 15, tzinfo=UTC), 1, min_gap_hours=4)
    assert (morning[0].day, morning[0].hour) == (1, 7)
    assert send_window_plan(dt(2026, 9, 1, 7, tzinfo=UTC), 1, min_gap_hours=4)[0].hour == 7
    at_start = send_window_plan(dt(2026, 9, 1, 18, tzinfo=UTC), 2, min_gap_hours=4)
    assert at_start[1] == dt(2026, 9, 2, 7, tzinfo=UTC)
    midday = send_window_plan(dt(2026, 9, 1, 12, tzinfo=UTC), 2, min_gap_hours=2,
                              quiet_start=13, quiet_end=15)
    assert [moment.hour for moment in midday] == [12, 15]

def test_reminder_cadence_orders_offsets_earliest_first():
    reminders = reminder_cadence(FIXTURE, [3, 72, 24])
    assert [(r.offset_hours, r.send_at, r.shifted_for_quiet) for r in reminders] == [
        (72, dt(2026, 9, 2, 18, tzinfo=UTC), False), (24, dt(2026, 9, 4, 18, tzinfo=UTC), False),
        (3, dt(2026, 9, 5, 15, tzinfo=UTC), False)]

def test_reminder_cadence_pulls_back_from_quiet_hours():
    pulled = reminder_cadence(FIXTURE, [20, 16, 8])
    assert [(r.offset_hours, r.send_at, r.shifted_for_quiet) for r in pulled] == [
        (20, dt(2026, 9, 4, 21, tzinfo=UTC), True), (16, dt(2026, 9, 4, 21, tzinfo=UTC), True),
        (8, dt(2026, 9, 5, 10, tzinfo=UTC), False)]
    at_end = reminder_cadence(FIXTURE, [11])[0]
    assert (at_end.send_at, at_end.shifted_for_quiet) == (dt(2026, 9, 5, 7, tzinfo=UTC), False)
    assert reminder_cadence(FIXTURE, [12])[0].send_at == dt(2026, 9, 4, 21, tzinfo=UTC)
    midday = reminder_cadence(FIXTURE, [4, 6], quiet_start=13, quiet_end=15)
    assert [(r.send_at.hour, r.shifted_for_quiet) for r in midday] == [(12, False), (12, True)]
    assert reminder_cadence(FIXTURE, []) == ()

BALLOT = ("j1", "ana", {"craft": 9000, "impact": 9000})
NOON = dt(2026, 9, 1, 12, tzinfo=UTC)

@pytest.mark.parametrize(("code", "call"), [
    ("award_weights_sum", lambda: weighted_total_bp({"craft": 1, "impact": 1},
                                                    {"craft": 6000, "impact": 3000})),
    ("award_weight_positive", lambda: weighted_total_bp({"craft": 1, "impact": 1},
                                                        {"craft": 0, "impact": 10000})),
    ("award_criteria_mismatch", lambda: weighted_total_bp({"craft": 5000}, W)),
    ("award_score_range", lambda: weighted_total_bp({"craft": 10001, "impact": 0}, W)),
    ("award_ballots_empty", lambda: rank_award([], W)),
    ("award_ballot_duplicate", lambda: rank_award([BALLOT, BALLOT], W)),
    ("award_conflict_duplicate", lambda: rank_award([BALLOT], W,
                                                    conflicts=[("j9", "ana")] * 2)),
    ("award_nominee_unjudged", lambda: rank_award([BALLOT], W, conflicts=[("j1", "ana")])),
    ("shortlist_places", lambda: shortlist_cut(SCORED, 0)),
    ("shortlist_empty", lambda: shortlist_cut([], 2)),
    ("shortlist_duplicate", lambda: shortlist_cut([("ana", 10), ("ana", 20)], 1)),
    ("shortlist_score_range", lambda: shortlist_cut([("ana", -1)], 1)),
    ("kit_cost", lambda: kit_book_value_cents(0, 0, 3, 0)),
    ("kit_salvage", lambda: kit_book_value_cents(1000, 1001, 3, 0)),
    ("kit_life", lambda: kit_book_value_cents(1000, 0, 0, 0)),
    ("kit_age", lambda: kit_book_value_cents(1000, 0, 3, -1)),
    ("kit_item_duplicate", lambda: kit_replacement_forecast([("b", 0, 3, 50), ("b", 1, 3, 50)])),
    ("kit_item_age", lambda: kit_replacement_forecast([("boots", -1, 3, 50)])),
    ("kit_item_life", lambda: kit_replacement_forecast([("boots", 0, 0, 50)])),
    ("kit_condition_range", lambda: kit_replacement_forecast([("boots", 0, 3, 101)])),
    ("kit_stock_negative", lambda: allocate_kit(-1, {"a": 3})),
    ("kit_reserve_negative", lambda: allocate_kit(5, {"a": 3}, reserve_units=-1)),
    ("kit_reserve_exceeds_stock", lambda: allocate_kit(5, {"a": 3}, reserve_units=6)),
    ("kit_roster_negative", lambda: allocate_kit(5, {"a": -1, "b": 4})),
    ("kit_roster_total", lambda: allocate_kit(5, {"a": 0})),
    ("incident_severity_range", lambda: incident_escalation(6, 0)),
    ("incident_prior_negative", lambda: incident_escalation(2, -1)),
    ("audience_recipient_blank", lambda: deduplicate_audience({"players": ["ana", " "]})),
    ("audience_empty", lambda: deduplicate_audience({"players": [], "parents": []})),
    ("campaign_send_naive", lambda: send_window_plan(dt(2026, 9, 1, 12), 1, min_gap_hours=4)),
    ("campaign_message_count", lambda: send_window_plan(NOON, 0, min_gap_hours=4)),
    ("campaign_gap_hours", lambda: send_window_plan(NOON, 2, min_gap_hours=169)),
    ("campaign_quiet_hour", lambda: send_window_plan(NOON, 1, min_gap_hours=4, quiet_start=24)),
    ("campaign_quiet_span", lambda: send_window_plan(NOON, 1, min_gap_hours=4,
                                                     quiet_start=7, quiet_end=7)),
    ("reminder_fixture_naive", lambda: reminder_cadence(dt(2026, 9, 5, 18), [24])),
    ("reminder_offset_duplicate", lambda: reminder_cadence(FIXTURE, [24, 24])),
    ("reminder_offset_range", lambda: reminder_cadence(FIXTURE, [721])),
])
def test_refusal_codes_are_stable_and_distinct(code, call):
    with refused(code, InputError):
        call()
