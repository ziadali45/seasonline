"""Appointment gate: grade floors, eligible tiers, conflict cooling-off."""

import random

from seasonline.errors import InputError
from seasonline.official_appointment import (
    ConflictDeclaration,
    appointment_gate,
    eligible_tiers,
)
from tests.factories import assert_refusals


def _gate(grade: int, tier: int = 1, role: str = "referee", *,
          home_club: str = "Alpha", away_club: str = "Beta",
          declarations: tuple[ConflictDeclaration, ...] = (),
          cooling_off_days: int = 365):
    return appointment_gate(
        grade, division_tier=tier, assignment_role=role,
        home_club=home_club, away_club=away_club, match_on="2027-03-01",
        declarations=declarations, cooling_off_days=cooling_off_days)


def test_grade_floor_and_headroom_by_tier_and_role() -> None:
    top = _gate(5, tier=1)
    assert (top.gate_required_level, top.gate_headroom) == (5, 0)
    assert top.gate_eligible is True
    short = _gate(4, tier=1)
    assert short.gate_eligible is False
    assert short.gate_blockers == ("grade_below_floor:4<5",)
    assistant = _gate(4, tier=1, role="assistant-1")
    assert assistant.gate_required_level == 4
    assert assistant.gate_eligible is True
    senior = _gate(9, tier=6)
    assert senior.gate_development is True
    assert _gate(9, tier=2).gate_development is False


def test_eligible_tiers_are_a_suffix() -> None:
    assert eligible_tiers(5, "referee") == tuple(range(1, 11))
    assert eligible_tiers(3, "referee") == tuple(range(3, 11))
    assert eligible_tiers(1, "referee", max_tier=6) == (5, 6)
    assert eligible_tiers(4, "assistant-1", max_tier=4) == (1, 2, 3, 4)


def test_conflict_current_and_cooling_off() -> None:
    current = _gate(6, declarations=(ConflictDeclaration("Beta", "family"),))
    assert current.gate_blockers == ("conflict_current:Beta:family",)
    cooling = _gate(6, declarations=(
        ConflictDeclaration("Alpha", "former-player", "2026-03-02"),))
    assert cooling.gate_blockers == ("conflict_cooling_off:Alpha:1d_left",)
    cooled = _gate(6, declarations=(
        ConflictDeclaration("Alpha", "former-player", "2026-03-01"),))
    assert cooled.gate_eligible is True
    unrelated = _gate(6, declarations=(ConflictDeclaration("Gamma", "member"),))
    assert unrelated.gate_eligible is True
    waived_by_policy = _gate(6, cooling_off_days=0, declarations=(
        ConflictDeclaration("Alpha", "employee", "2027-02-01"),))
    assert waived_by_policy.gate_eligible is True


def test_appointment_refusals() -> None:
    appointment_cases = (
        ("appointment_grade_range", lambda: _gate(11)),
        ("appointment_max_tier", lambda: eligible_tiers(5, "referee", max_tier=21)),
        ("appointment_club_blank", lambda: _gate(6, home_club=" ")),
        ("appointment_clubs_same", lambda: _gate(6, away_club="Alpha")),
        ("appointment_cooling_off", lambda: _gate(6, cooling_off_days=3651)),
        ("appointment_conflict_club",
         lambda: _gate(6, declarations=(ConflictDeclaration(" ", "member"),))),
        ("appointment_conflict_relation",
         lambda: _gate(6, declarations=(ConflictDeclaration("Alpha", "fan"),))),
        ("appointment_conflict_future", lambda: _gate(6, declarations=(
            ConflictDeclaration("Alpha", "member", "2027-04-01"),))),
    )
    assert_refusals(appointment_cases, InputError)


def test_appointment_property_grade_monotonicity() -> None:
    rng = random.Random(260502)
    for appointment_trial in range(60):
        tier = rng.randint(1, 10)
        role = rng.choice(("referee", "assistant-1", "fourth-official"))
        verdicts = [_gate(grade, tier=tier, role=role).gate_eligible
                    for grade in range(1, 11)]
        assert verdicts == sorted(verdicts)
        assert appointment_trial >= 0


def _offer(official: int, status: str, match_on: str = "2027-03-06",
           responded_on: str | None = None):
    from seasonline.official_appointment import OfferRecord

    return OfferRecord(official, match_on, status, responded_on)


def test_decline_patterns_flags_and_order() -> None:
    from seasonline.official_appointment import decline_patterns

    offers = [_offer(1, "declined", responded_on="2027-03-05"),
              _offer(1, "declined", responded_on="2027-03-04"),
              _offer(1, "declined", responded_on="2027-02-01"),
              _offer(1, "completed"), _offer(1, "completed"),
              _offer(2, "no-show"), _offer(2, "no-show"),
              _offer(2, "completed"),
              _offer(3, "declined"), _offer(3, "offered")]
    patterns = decline_patterns(offers)
    assert [pattern.pattern_official_id for pattern in patterns] == [1, 3, 2]
    chronic = patterns[0]
    assert (chronic.pattern_offers, chronic.pattern_declines) == (5, 3)
    assert chronic.pattern_decline_bp == 6000
    assert chronic.pattern_late_declines == 2
    assert chronic.pattern_flags == ("chronic_decliner", "late_declines")
    assert patterns[1].pattern_flags == ()
    assert patterns[2].pattern_flags == ("unreliable",)
    assert patterns[2].pattern_completed == 1


def test_unavailable_ranges_inclusive_and_earliest_named() -> None:
    from seasonline.official_appointment import unavailable_on

    ranges = (("2027-03-05", "2027-03-10"), ("2027-03-01", "2027-03-20"))
    assert unavailable_on(ranges, match_on="2027-03-10") == ranges[1]
    assert unavailable_on(ranges, match_on="2027-03-21") is None
    assert unavailable_on((), match_on="2027-03-10") is None


def test_decline_pattern_refusals() -> None:
    from seasonline.official_appointment import decline_patterns, unavailable_on

    pattern_cases = (
        ("appointment_offers_empty", lambda: decline_patterns([])),
        ("appointment_late_decline_days",
         lambda: decline_patterns([_offer(1, "completed")], late_decline_days=31)),
        ("appointment_chronic_bp",
         lambda: decline_patterns([_offer(1, "completed")], chronic_decline_bp=0)),
        ("appointment_chronic_offers",
         lambda: decline_patterns([_offer(1, "completed")], chronic_min_offers=0)),
        ("appointment_offer_official",
         lambda: decline_patterns([_offer(0, "completed")])),
        ("appointment_offer_status",
         lambda: decline_patterns([_offer(1, "maybe")])),
        ("appointment_response_after_match", lambda: decline_patterns(
            [_offer(1, "declined", responded_on="2027-03-07")])),
        ("appointment_unavailable_span", lambda: unavailable_on(
            (("2027-03-10", "2027-03-01"),), match_on="2027-03-05")),
    )
    assert_refusals(pattern_cases, InputError)


def test_season_official_assessment_board(repo, setup) -> None:
    from seasonline.official_adapters import season_official_assessment
    from tests.factories import ACTOR, AT, make_fixture, make_official

    senior = make_official(repo, "Senior Ref", qualification_level=6)
    make_official(repo, "Unused Ref", qualification_level=2)
    fixture = make_fixture(repo, setup)
    repo.create("official-assignment", {
        "fixture_id": fixture["id"], "official_id": senior["id"],
        "assignment_role": "referee"}, actor=ACTOR, at=AT, status="completed")
    board = season_official_assessment(
        repo, int(setup["season"]["id"]), as_of="2027-06-01")
    assert board["panel_size"] == 2
    assert board["unused"] == 1
    by_name = {entry["official"]: entry for entry in board["officials"]}
    assert by_name["Senior Ref"]["completed"] == 1
    assert by_name["Senior Ref"]["eligible_referee_tiers"][0] == 1
    assert by_name["Unused Ref"]["eligible_referee_tiers"] == [4, 5, 6, 7, 8, 9, 10]
