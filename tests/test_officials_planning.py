import datetime as _dt

import pytest

from seasonline import officials_planning as _op
from seasonline.errors import InputError as _InputError
from tests.factories import assert_refusals, refused

KICKOFF = _dt.datetime(2027, 3, 6, 15, 0)


def _candidate(**overrides):
    candidate_values = {"official_id": 1, "level": 5, "travel_km": 10, "affiliated_team_id": None,
              "familiar_team_ids": frozenset(),
              "availability": ((KICKOFF - _dt.timedelta(hours=2),
                                KICKOFF + _dt.timedelta(hours=4)),),
              "last_assignment_end": None, "status": "active"}
    candidate_values.update(overrides)
    return _op.OfficialCandidate(**candidate_values)


def _fixture(**fixture_overrides):
    fixture_values = {"division_tier": 1, "home_team_id": 1, "away_team_id": 2,
                      "kickoff": KICKOFF}
    fixture_values.update(fixture_overrides)
    return _op.FixtureNeed(**fixture_values)


@pytest.mark.parametrize("tier,role,expected_level", [
    (1, "referee", 5), (1, "assistant", 4), (1, "fourth_official", 3),
    (2, "referee", 4), (2, "fourth_official", 2), (3, "assistant", 2),
    (5, "referee", 1), (6, "referee", 1), (6, "assistant", 1), (4, "fourth_official", 1),])
def test_required_level_by_tier_and_role(tier, role, expected_level):
    assert _op.required_level_for_role(tier, role) == expected_level


@pytest.mark.parametrize("level,travel_km,rest,familiar,expected_score", [
    (5, 10, None, frozenset(), (70, 30, 20, 20, 0)),
    (8, 0, _dt.timedelta(hours=80), frozenset({1, 2}), (102, 42, 30, 20, 10)),
    (10, 45, _dt.timedelta(hours=13), frozenset({1}), (61, 50, 0, 6, 5)),
    (6, 29, _dt.timedelta(hours=24), frozenset({9}), (47, 34, 1, 12, 0)),
    (7, 30, _dt.timedelta(hours=48), frozenset({2, 9}), (59, 38, 0, 16, 5)),
    (9, 31, _dt.timedelta(hours=72), frozenset(), (66, 46, 0, 20, 0)),
    (5, 10, _dt.timedelta(hours=71, minutes=59), frozenset(), (66, 30, 20, 16, 0)),
    (5, 10, _dt.timedelta(hours=47, minutes=59), frozenset({1, 2}), (72, 30, 20, 12, 10)),
    (5, 10, _dt.timedelta(hours=23, minutes=59), frozenset(), (56, 30, 20, 6, 0)),
    (5, 10, _dt.timedelta(hours=12), frozenset({2}), (61, 30, 20, 6, 5)),])
def test_score_assignment_components(level, travel_km, rest, familiar, expected_score):
    test_last_end = None if rest is None else KICKOFF - rest
    test_result = _op.score_assignment(_candidate(level=level, travel_km=travel_km,
                                         familiar_team_ids=familiar,
                                         last_assignment_end=test_last_end), _fixture())
    assert (test_result.total, test_result.level_points, test_result.travel_points,
            test_result.rest_points, test_result.familiarity_points) == expected_score
    assert test_result.official_id == 1


def test_assistant_role_needs_lower_level():
    test_assistant_score = _op.score_assignment(_candidate(level=4), _fixture(role="assistant"))
    assert (test_assistant_score.level_points, test_assistant_score.total) == (30, 70)


@pytest.mark.parametrize("overrides,reason_code", [
    ({"status": "suspended"}, "official_not_active"),
    ({"affiliated_team_id": 2}, "affiliated_with_playing_team"),
    ({"level": 4}, "level_below_required"),
    ({"availability": ()}, "outside_availability"),
    ({"availability": ((KICKOFF - _dt.timedelta(hours=1),
                        KICKOFF + _dt.timedelta(minutes=89)),)}, "outside_availability"),
    ({"availability": ((KICKOFF + _dt.timedelta(minutes=1),
                        KICKOFF + _dt.timedelta(hours=4)),)}, "outside_availability"),
    ({"last_assignment_end": KICKOFF - _dt.timedelta(hours=11, minutes=59)},
     "insufficient_rest"),
    ({"last_assignment_end": KICKOFF + _dt.timedelta(hours=1)}, "insufficient_rest"),
    ({"status": "suspended", "affiliated_team_id": 1, "level": 1}, "official_not_active"),
    ({"affiliated_team_id": 1, "level": 1}, "affiliated_with_playing_team"),])
def test_ineligible_official_refusal_reasons(overrides, reason_code):
    test_recommendation = _op.recommend_appointments((_candidate(**overrides),), _fixture())
    assert test_recommendation.ranked == ()
    assert test_recommendation.refused == ((1, reason_code),)
    with refused("official_ineligible", _InputError, reason_code):
        _op.score_assignment(_candidate(**overrides), _fixture())


@pytest.mark.parametrize("crew_tier,expected_crew", [
    (1, (("referee", 1), ("assistant", 2), ("fourth_official", 1))),
    (2, (("referee", 1), ("assistant", 2))),
    (3, (("referee", 1), ("assistant", 1))),
    (4, (("referee", 1), ("assistant", 1))),
    (5, (("referee", 1),)),
    (6, (("referee", 1),)),])
def test_crew_requirements_by_tier(crew_tier, expected_crew):
    assert _op.crew_requirements(crew_tier) == expected_crew


@pytest.mark.parametrize("tier,assigned,complete,basis_points,missing,surplus", [
    (1, ("referee", "assistant"), False, 5000,
     (("assistant", 1), ("fourth_official", 1)), ()),
    (1, ("referee", "assistant", "assistant", "assistant", "fourth_official"),
     True, 10000, (), (("assistant", 1),)),  # tier 1 surplus assistant
    (6, ("referee", "fourth_official"), True, 10000, (), (("fourth_official", 1),)),
    (3, (), False, 0, (("referee", 1), ("assistant", 1)), ()),
    (2, ("referee", "assistant", "assistant", "assistant"),
     True, 10000, (), (("assistant", 1),)),  # tier 2 surplus assistant
    (4, ("assistant",), False, 5000, (("referee", 1),), ()),
    (5, ("assistant", "assistant"), False, 0, (("referee", 1),), (("assistant", 2),)),
    (1, ("referee", "assistant", "assistant"), False, 7500,
     (("fourth_official", 1),), ()),])
def test_crew_completeness_counts(tier, assigned, complete, basis_points, missing, surplus):
    test_status = _op.crew_completeness(tier, assigned)
    assert (test_status.complete, test_status.completeness_basis_points,
            test_status.missing, test_status.surplus) == (complete, basis_points, missing, surplus)
    assert test_status.required == _op.crew_requirements(tier)


def test_recommendation_ranking_ties_and_refusals():
    test_pool = (_candidate(official_id=5, status="suspended"),
            _candidate(official_id=2, level=5, travel_km=10),
            _candidate(official_id=1, level=6, travel_km=14),
            _candidate(official_id=4, level=1),
            _candidate(official_id=3, level=5, travel_km=10))
    test_full = _op.recommend_appointments(test_pool, _fixture())
    assert tuple(test_score.official_id for test_score in test_full.ranked) == (2, 3, 1)
    assert tuple(test_score.total for test_score in test_full.ranked) == (70, 70, 70)
    assert test_full.refused == ((4, "level_below_required"), (5, "official_not_active"))
    test_limited = _op.recommend_appointments(test_pool, _fixture(), limit=2)
    assert tuple(test_score.official_id for test_score in test_limited.ranked) == (2, 3)
    assert test_limited.refused == test_full.refused


def test_recommendation_empty_pool():
    test_empty = _op.recommend_appointments((), _fixture())
    assert (test_empty.ranked, test_empty.refused) == ((), ())


@pytest.mark.parametrize("minutes_before,urgency_tier,respond,standby", [
    (0, "critical", 15, 15000), (120, "critical", 15, 15000),
    (121, "urgent", 30, 12500), (360, "urgent", 30, 12500),
    (361, "priority", 120, 11000), (1440, "priority", 120, 11000),
    (1441, "standard", 480, 10000), (4320, "standard", 480, 10000),
    (4321, "routine", 1440, 10000), (10080, "routine", 1440, 10000),])
def test_replacement_urgency_bands(minutes_before, urgency_tier, respond, standby):
    test_withdrawn = KICKOFF - _dt.timedelta(minutes=minutes_before)
    urgency = _op.replacement_urgency(KICKOFF, test_withdrawn)
    assert (urgency.tier, urgency.minutes_to_kickoff, urgency.respond_within_minutes,
            urgency.standby_basis_points) == (urgency_tier, minutes_before, respond, standby)


def test_replacement_urgency_floors_partial_minutes():
    partial = _op.replacement_urgency(KICKOFF, KICKOFF - _dt.timedelta(minutes=119, seconds=30))
    assert (partial.tier, partial.minutes_to_kickoff) == ("critical", 119)


def test_officials_planning_refusal_codes() -> None:
    assert_refusals([(lambda: _op.required_level_for_role(0, "referee"), "invalid_division_tier"),
    (lambda: _op.required_level_for_role(7, "referee"), "invalid_division_tier"),
    (lambda: _op.required_level_for_role(1, "linesman"), "unknown_role"),
    (lambda: _op.crew_requirements(0), "invalid_division_tier"),
    (lambda: _op.crew_completeness(7, ("referee",)), "invalid_division_tier"),
    (lambda: _op.crew_completeness(1, ("referee", "var")), "unknown_role"),
    (lambda: _op.score_assignment(_candidate(travel_km=-1), _fixture()), "invalid_candidate"),
    (lambda: _op.score_assignment(_candidate(level=0), _fixture()), "invalid_candidate"),
    (lambda: _op.score_assignment(_candidate(level=11), _fixture()), "invalid_candidate"),
    (lambda: _op.score_assignment(_candidate(official_id=0), _fixture()), "invalid_candidate"),
    (lambda: _op.score_assignment(_candidate(
        availability=((KICKOFF, KICKOFF),)), _fixture()), "invalid_availability"),
    (lambda: _op.score_assignment(_candidate(), _fixture(home_team_id=2)), "fixture_same_team"),
    (lambda: _op.score_assignment(_candidate(), _fixture(duration_minutes=0)), "invalid_fixture"),
    (lambda: _op.recommend_appointments((_candidate(), _candidate()), _fixture()),
     "duplicate_official"),
    (lambda: _op.recommend_appointments((), _fixture(), limit=0), "invalid_limit"),
    (lambda: _op.recommend_appointments((), _fixture(), limit=-3), "invalid_limit"),
    (lambda: _op.replacement_urgency(KICKOFF, KICKOFF + _dt.timedelta(minutes=1)),
     "withdrawal_after_kickoff"), ])
