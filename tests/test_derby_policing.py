"""Derby policing and stewarding plan."""

from seasonline.derby_policing import (
    DerbyPlan,
    DerbyTopup,
    DerbyZone,
    derby_policing_plan,
    derby_policing_topup,
)
from seasonline.errors import RefusalError
from tests.factories import refusal_batch

ZONES = (
    DerbyZone("North", 10000, 9000, 80, False),
    DerbyZone("Away End", 4000, 3000, 92, True),
    DerbyZone("Family", 5000, 4000, 10, False),
    DerbyZone("East", 6000, 5000, 55, False),
)


def _plan(zones: tuple[DerbyZone, ...] = ZONES, *, expected_crowd: int = 21000,
          history_points: int = 20, stewards_available: int = 200,
          police_available: int = 60, steward_cost_cents: int = 12000,
          police_cost_cents: int = 45000) -> DerbyPlan:
    return derby_policing_plan(
        zones, expected_crowd=expected_crowd, history_points=history_points,
        stewards_available=stewards_available,
        police_available=police_available,
        steward_cost_cents=steward_cost_cents,
        police_cost_cents=police_cost_cents)


def test_ready_plan_exact_figures() -> None:
    plan = _plan()
    assert (plan.plan_category, plan.plan_category_score) == ("B", 50)
    assert (plan.plan_total_capacity, plan.plan_buffer_seats) == (25000, 400)
    assert (plan.plan_sellable_seats, plan.plan_occupancy_bp) == (24600, 8536)
    assert (plan.plan_stewards_needed, plan.plan_police_needed) == (180, 53)
    assert plan.plan_steward_cost_cents == 2160000
    assert plan.plan_police_cost_cents == 2385000
    assert plan.plan_deployment_cost_cents == 4545000
    assert plan.plan_verdict == "ready"
    lines = {line.line_zone: line for line in plan.plan_lines}
    away = lines["Away End"]
    assert (away.line_band, away.line_buffer_seats) == ("severe", 400)
    assert (away.line_sellable_seats, away.line_stewards_needed) == (3600, 40)
    assert [lines[n].line_stewards_needed
            for n in ("North", "East", "Family")] == [90, 34, 16]


def test_shortfall_names_zones_left_short() -> None:
    plan = _plan(stewards_available=100, police_available=40)
    assert plan.plan_steward_shortfall == 80
    assert plan.plan_police_shortfall == 13
    assert plan.plan_verdict == "both_shortfalls"
    assert plan.plan_short_zones == ("East", "North", "Family")
    lines = {line.line_zone: line for line in plan.plan_lines}
    # Highest risk is filled first: the away end is fully staffed
    # while the low-risk family stand gets nobody.
    assert lines["Away End"].line_stewards_allocated == 40
    assert lines["Away End"].line_verdict == "staffed"
    assert lines["North"].line_stewards_allocated == 60
    assert lines["North"].line_steward_shortfall == 30
    assert lines["Family"].line_stewards_allocated == 0
    assert lines["Family"].line_verdict == "short"
    police_only = _plan(police_available=52)
    assert police_only.plan_verdict == "police_shortfall"
    assert police_only.plan_short_zones == ()


def test_risk_bands_and_buffer_rounding() -> None:
    zones = tuple(DerbyZone(f"Z{rating}", 10000, 7500, rating, False)
                  for rating in (24, 25, 50, 75, 90))
    plan = _plan(zones, expected_crowd=37500, history_points=0,
                 stewards_available=999, police_available=999)
    lines = {line.line_zone: line for line in plan.plan_lines}
    assert [lines[f"Z{r}"].line_band for r in (24, 25, 50, 75, 90)] == [
        "low", "moderate", "elevated", "high", "severe"]
    assert [lines[f"Z{r}"].line_stewards_needed
            for r in (24, 25, 50, 75, 90)] == [30, 38, 50, 75, 100]
    small = _plan((DerbyZone("Away", 3333, 100, 30, True),),
                  expected_crowd=100, history_points=0)
    line = small.plan_lines[0]
    assert line.line_buffer_seats == 100
    assert line.line_sellable_seats == 3233
    assert line.line_stewards_needed == 2
    assert small.plan_category == "C"
    assert small.plan_police_needed == 8


def test_police_category_thresholds() -> None:
    cases = ((4999, 0, "C", 8), (5000, 20, "B", 24),
             (35000, 14, "B", 88), (35000, 15, "A", 140))
    for crowd, history, category, officers in cases:
        plan = _plan((DerbyZone("Only", crowd + 1000, crowd, 0, False),),
                     expected_crowd=crowd, history_points=history,
                     stewards_available=9999, police_available=9999)
        assert plan.plan_category == category
        assert plan.plan_police_needed == officers


def test_plan_refusals() -> None:
    bad_zone = lambda zone: _plan((zone,), expected_crowd=1)  # noqa: E731
    with refusal_batch("derby_plan", RefusalError) as batch:
        batch.case("derby_no_zones", lambda: _plan(()))
        batch.case("derby_zone_duplicate", lambda: _plan(ZONES + ZONES[:1]))
        batch.case("derby_zone_name_blank",
                   lambda: bad_zone(DerbyZone(" ", 10, 1, 0, False)))
        batch.case("derby_zone_capacity_not_positive",
                   lambda: bad_zone(DerbyZone("A", 0, 0, 0, False)))
        batch.case("derby_zone_expected_negative",
                   lambda: bad_zone(DerbyZone("A", 10, -1, 0, False)))
        batch.case("derby_risk_out_of_range",
                   lambda: bad_zone(DerbyZone("A", 10, 1, 101, False)))
        batch.case("derby_zone_expected_over_sellable",
                   lambda: _plan((DerbyZone("A", 1000, 950, 90, True),),
                                  expected_crowd=950))
        batch.case("derby_crowd_not_positive", lambda: _plan(expected_crowd=0))
        batch.case("derby_crowd_mismatch", lambda: _plan(expected_crowd=21001))
        batch.case("derby_history_out_of_range", lambda: _plan(history_points=61))
        batch.case("derby_available_negative",
                   lambda: _plan(stewards_available=-1))
        batch.case("derby_cost_negative", lambda: _plan(police_cost_cents=-1))


def _topup(stewards: int, police: int, extra_stewards: int,
           extra_police: int) -> DerbyTopup:
    return derby_policing_topup(
        ZONES, expected_crowd=21000, history_points=20,
        stewards_available=stewards, police_available=police,
        extra_stewards=extra_stewards, extra_police=extra_police,
        steward_cost_cents=12000, police_cost_cents=45000)


def test_topup_closes_gap_and_prices_surplus() -> None:
    topup = _topup(100, 40, 90, 13)
    assert topup.topup_category == "B"
    assert (topup.topup_useful_stewards, topup.topup_useful_police) == (80, 13)
    assert (topup.topup_surplus_stewards, topup.topup_surplus_police) == (10, 0)
    assert topup.topup_steward_shortfall_after == 0
    assert topup.topup_police_shortfall_after == 0
    assert topup.topup_short_zones_after == ()
    assert topup.topup_cost_cents == 1665000
    assert topup.topup_verdict == "gap_closed"


def test_topup_gap_remains_and_already_ready() -> None:
    partial = _topup(100, 40, 50, 20)
    assert partial.topup_verdict == "gap_remains"
    assert partial.topup_steward_shortfall_after == 30
    assert partial.topup_short_zones_after == ("Family", "East")
    assert partial.topup_surplus_police == 7
    assert partial.topup_cost_cents == 1500000
    ready = _topup(200, 60, 5, 0)
    assert ready.topup_verdict == "already_ready"
    assert ready.topup_useful_stewards == 0
    assert ready.topup_surplus_stewards == 5
    assert ready.topup_cost_cents == 60000
    with refusal_batch("derby_topup", RefusalError) as batch:
        batch.case("derby_topup_negative", lambda: _topup(100, 40, -1, 0))
        batch.case("derby_topup_negative", lambda: _topup(100, 40, 0, -1))
