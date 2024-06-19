"""Venue certification ladder and inspection/hosting judgements."""

import random

from seasonline.errors import InputError
from seasonline.venue_certification import VenueFacts, certify_venue
from tests.factories import assert_refusals


def test_certification_levels_and_next_blockers() -> None:
    stadium = certify_venue(VenueFacts(8000, 750, "grass", 2, 6))
    assert stadium.certified_level == "A"
    assert stadium.certified_next_level is None
    assert stadium.certified_next_blockers == ()
    town = certify_venue(VenueFacts(2500, 250, "artificial", 1, 4))
    assert town.certified_level == "B"
    assert town.certified_next_level == "A"
    assert town.certified_next_blockers == (
        "capacity:2500/5000", "floodlights:250/500lux",
        "surface:artificial_not_for_A", "pitches:1/2")
    village = certify_venue(VenueFacts(300, 0, "grass", 1, 2))
    assert village.certified_level == "D"
    assert village.certified_next_blockers == (
        "capacity:300/500", "floodlights:0/100lux")
    field = certify_venue(VenueFacts(0, 0, "hard", 1, 0))
    assert field.certified_level == "E"
    assert field.certified_next_level == "D"


def test_certification_boundary_capacity_and_lux() -> None:
    exact_b = certify_venue(VenueFacts(2000, 200, "hybrid", 1, 4))
    assert exact_b.certified_level == "B"
    one_short = certify_venue(VenueFacts(1999, 200, "hybrid", 1, 4))
    assert one_short.certified_level == "C"
    assert one_short.certified_next_blockers == ("capacity:1999/2000",)


def test_certification_refusals() -> None:
    certification_cases = (
        ("venue_capacity_negative",
         lambda: certify_venue(VenueFacts(-1, 0, "grass", 1))),
        ("venue_floodlight_lux",
         lambda: certify_venue(VenueFacts(100, 5001, "grass", 1))),
        ("venue_surface", lambda: certify_venue(VenueFacts(100, 0, "mud", 1))),
        ("venue_pitches_range",
         lambda: certify_venue(VenueFacts(100, 0, "grass", 0))),
        ("venue_changing_rooms",
         lambda: certify_venue(VenueFacts(100, 0, "grass", 1, 41))),
    )
    assert_refusals(certification_cases, InputError)


def test_certification_property_capacity_monotonicity() -> None:
    rng = random.Random(260503)
    order = "ABCDE"
    for certification_trial in range(60):
        lux = rng.choice((0, 100, 200, 500, 900))
        surface = rng.choice(("grass", "hybrid", "artificial", "hard"))
        levels = [order.index(certify_venue(
            VenueFacts(capacity, lux, surface, 2, 4)).certified_level)
            for capacity in (0, 100, 500, 2000, 5000, 9000)]
        assert levels == sorted(levels, reverse=True)
        assert certification_trial >= 0


def _inspection(items: list, *, inspected_on: str = "2026-08-15",
                as_of: str = "2027-01-15", pass_score: int = 70,
                valid_months: int = 12, remedial_days: int = 30):
    from seasonline.venue_certification import inspection_verdict

    return inspection_verdict(items, inspected_on=inspected_on, as_of=as_of,
                              pass_score=pass_score,
                              valid_months=valid_months,
                              remedial_days=remedial_days)


def test_inspection_weighted_score_and_critical_gate() -> None:
    from seasonline.venue_certification import InspectionItem

    judged = _inspection([
        InspectionItem("pitch", 90, item_weight_bp=5000),
        InspectionItem("floodlights", 60, item_critical=True,
                       item_weight_bp=3000),
        InspectionItem("changing rooms", 80, item_weight_bp=2000)])
    # (90*5000 + 60*3000 + 80*2000) * 100 // 10000 = 7900bp
    assert judged.inspection_score_bp == 7900
    assert judged.inspection_passed is False
    assert judged.inspection_failed_items == ("floodlights",)
    assert judged.inspection_critical_failures == ("floodlights",)
    assert judged.inspection_valid_until == "2027-08-15"
    assert judged.inspection_days_left == 212
    assert judged.inspection_remedial_due_on == "2026-09-14"
    clean = _inspection([InspectionItem("pitch", 70, item_critical=True)])
    assert clean.inspection_passed is True
    assert clean.inspection_remedial_due_on is None


def test_inspection_expiry_and_refusals() -> None:
    from seasonline.venue_certification import InspectionItem

    expired = _inspection([InspectionItem("pitch", 95)],
                          inspected_on="2025-01-31", as_of="2026-02-01")
    assert expired.inspection_days_left == -1
    assert expired.inspection_valid_until == "2026-01-31"
    inspection_cases = (
        ("venue_inspection_empty", lambda: _inspection([])),
        ("venue_inspection_pass_score",
         lambda: _inspection([InspectionItem("pitch", 90)], pass_score=0)),
        ("venue_inspection_validity",
         lambda: _inspection([InspectionItem("pitch", 90)], valid_months=61)),
        ("venue_remedial_days",
         lambda: _inspection([InspectionItem("pitch", 90)], remedial_days=0)),
        ("venue_inspection_item_blank",
         lambda: _inspection([InspectionItem(" ", 90)])),
        ("venue_inspection_item_duplicate", lambda: _inspection(
            [InspectionItem("pitch", 90), InspectionItem("pitch", 80)])),
        ("venue_inspection_score_range",
         lambda: _inspection([InspectionItem("pitch", 101)])),
        ("venue_inspection_weight", lambda: _inspection(
            [InspectionItem("pitch", 90, item_weight_bp=0)])),
        ("venue_inspection_future", lambda: _inspection(
            [InspectionItem("pitch", 90)], inspected_on="2027-02-01")),
    )
    assert_refusals(inspection_cases, InputError)


def test_hosting_tier_floor_and_safety_derating() -> None:
    from seasonline.venue_certification import hosting_verdict

    hosting_town = certify_venue(VenueFacts(2500, 250, "artificial", 1, 4))
    tier_two = hosting_verdict(hosting_town, division_tier=2,
                               expected_attendance=2250)
    assert tier_two.hosting_eligible is True
    assert tier_two.hosting_safe_capacity == 2250
    assert tier_two.hosting_derated_places == 250
    assert tier_two.hosting_highest_tier == 2
    top_flight = hosting_verdict(hosting_town, division_tier=1)
    assert top_flight.hosting_blockers == (
        "certification:B_hosts_tier_2_and_below",)
    crowded = hosting_verdict(hosting_town, division_tier=3,
                              expected_attendance=2251)
    assert crowded.hosting_blockers == (
        "attendance_over_safe_capacity:2251/2250",)
    hosting_village = certify_venue(VenueFacts(300, 0, "grass", 1, 2))
    assert hosting_verdict(hosting_village, division_tier=7).hosting_eligible is True
    assert hosting_verdict(hosting_village, division_tier=5).hosting_eligible is False


def test_hosting_inspection_gates_and_refusals() -> None:
    from seasonline.venue_certification import InspectionItem, hosting_verdict

    hosting_stadium = certify_venue(VenueFacts(8000, 750, "grass", 2, 6))
    failed = _inspection([InspectionItem("floodlights", 40, item_critical=True)])
    blocked = hosting_verdict(hosting_stadium, division_tier=1, inspection=failed)
    assert blocked.hosting_blockers == ("inspection_failed",)
    stale_inspection = _inspection(
        [InspectionItem("pitch", 95)], inspected_on="2025-01-31",
        as_of="2026-02-01", valid_months=12)
    stale = hosting_verdict(hosting_stadium, division_tier=1, inspection=stale_inspection)
    assert stale.hosting_blockers == ("inspection_expired:1d",)
    hosting_cases = (
        ("venue_hosting_tier",
         lambda: hosting_verdict(hosting_stadium, division_tier=21)),
        ("venue_safety_bp",
         lambda: hosting_verdict(hosting_stadium, division_tier=1, safety_bp=0)),
        ("venue_expected_attendance", lambda: hosting_verdict(
            hosting_stadium, division_tier=1, expected_attendance=-1)),
    )
    assert_refusals(hosting_cases, InputError)


def test_venue_certification_adapter_over_stored_row(repo) -> None:
    from seasonline.venue_adapters import venue_certification
    from tests.factories import make_venue

    ground = make_venue(repo, "Town Ground", capacity=2500, surface="Artificial",
                        pitches=1, floodlights=True)
    board = venue_certification(repo, int(ground["id"]), as_of="2027-01-15",
                                division_tier=2, floodlight_lux=250,
                                changing_rooms=4)
    assert board["certified_level"] == "B"
    assert board["hosting_eligible"] is True
    assert board["safe_capacity"] == 2250
    bare = make_venue(repo, "Bare Field")
    from seasonline.errors import RefusalError
    from tests.factories import refused

    with refused("venue_capacity_unknown", RefusalError):
        venue_certification(repo, int(bare["id"]), as_of="2027-01-15")
